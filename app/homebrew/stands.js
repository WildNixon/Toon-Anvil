/**
 * "How this book stands": what of a book that was read is in the library, whole or not, and what of it works.
 *
 * Six steps, each with a state, a count in words, and the things behind it. "Found" is not "works", so they are
 * counted apart, and nothing here is changed: it looks and says. It is counted anew from the book and the library
 * each time, so it is never older than they are.
 *
 * Pure functions, no DOM. The screen, and where the things come from, is book-page.js.
 */
import { enlivened, usesIn } from '../core/featurecards.js';
import { NAMES } from './addall.js';
import { asksForARoll } from './spell-in.js';

export const STATES = { done: 'Done', you: 'Needs you', cannot: 'Cannot be done here', not: 'Not yet' };

const many = (n, [one, more]) => `${n} ${n === 1 ? one : more}`;
const listed = (l) => (l.length < 2 ? l.join('') : `${l.slice(0, -1).join(', ')} and ${l.at(-1)}`);
const flat = (s) => String(s ?? '').normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
const few = (l, n = 4) => (l.length > n ? `${l.slice(0, n).join(', ')} and ${l.length - n} more` : listed(l));

/* ------------------------------------------------------------------ */
/* read back: a saved thing against the page it came from               */
/* ------------------------------------------------------------------ */

/** Every string and number of a record in one text, without the marks of a page. */
function wordsOf(x) {
  const out = [];
  const into = (v) => {
    if (typeof v === 'string' || typeof v === 'number') out.push(String(v));
    else if (v && typeof v === 'object') for (const [k, y] of Object.entries(v)) { out.push(k.replace(/([A-Z])/g, ' $1')); into(y); }
  };
  into(x);
  return out.join(' ').replace(/<[^>]*>/g, ' ').replace(/&\w+;/g, ' ');
}
/** The words that tell one text from another, in their order. A word that is cut at the end of a line is one word. */
const telling = (text) => [...new Set(String(text ?? '').normalize('NFKD').replace(/\p{M}/gu, '').replace(/(\p{L})-\s*\n\s*(\p{Ll})/gu, '$1$2').toLowerCase().match(/\p{L}{5,}/gu) || [])];

/** A few words are always lost to the making of a record: a heading, a cut word. So many, and such a share of them, are not. */
const LEAST = 6;
const SHARE = 0.2;
const without = (said, has) => { const there = new Set(telling(has)); return telling(said).filter((w) => !there.has(w)); };
function lostWords(said, has) {
  const gone = without(said, has);
  return gone.length >= LEAST && gone.length / telling(said).length > SHARE ? gone : [];
}
/** Is this the same text, whatever it is called? Of a short one every word counts. */
const sameWords = (said, has) => telling(said).length > 1 && without(said, has).length <= (telling(said).length < LEAST ? 0 : telling(said).length * SHARE);

const GROUPS = ['features', 'traits', 'benefits', 'actions', 'bonusActions', 'reactions', 'legendaryActions'];
const inParts = (r) => GROUPS.flatMap((g) => (Array.isArray(r?.[g]) ? r[g] : [])).filter((f) => f && f.name);
/** Numbers a creature is nothing without. */
const NUMBERS = { ac: 'Armor Class', hp: 'Hit Points', crText: 'Challenge Rating' };

/**
 * What of `row`, as the book was read, is not in `saved`: sentences, and none when it is whole. `row` is an entry of
 * the book's list: { title, text, record? }, or a subclass with its features. What somebody added to it is no fault.
 */
export function notInIt(kind, row, saved) {
  const out = [];
  const found = inParts(row.features ? { features: row.features } : row.record);
  const mine = inParts(saved);
  const about = `${saved.text || ''} ${saved.about || ''}`;
  // A class keeps what there is to choose from beside its features, and not in them.
  const beside = wordsOf(Object.fromEntries(Object.entries(saved).filter(([k]) => !GROUPS.includes(k))));
  const free = mine.filter((m) => !found.some((f) => flat(f.name) === flat(m.name)));
  const gone = [];
  const lost = [];
  for (const f of found) {
    let at = mine.filter((m) => flat(m.name) === flat(f.name));
    if (!at.length && flat(f.name)) {
      // One that was given another name is there by its words.
      const other = free.findIndex((m) => sameWords(f.text, wordsOf(m)));
      if (other < 0) {
        // The age and the languages of a species stand in its introduction.
        if (!flat(about).includes(flat(f.name)) || without(f.text, about).length) gone.push(f.name);
        continue;
      }
      at = free.splice(other, 1);
    }
    if (f.level && !f.levelGuessed && !at.some((m) => !m.level || Number(m.level) === Number(f.level))) out.push(`${f.name} is at level ${at[0].level}, and the book has it at ${f.level}.`);
    lost.push(...lostWords(f.text, `${at.map(wordsOf).join(' ')} ${beside}`));
  }
  if (gone.length) out.push(`${gone.length === 1 ? 'A part of the book is' : `${gone.length} parts of the book are`} not in it: ${few(gone)}.`);
  const level = row.record?.level;
  if (kind === 'spell' && Number.isFinite(level) && saved.level !== level) out.push(`It is level ${saved.level}, and the book has ${level}.`);
  if (kind === 'monster' && row.record) {
    for (const [k, name] of Object.entries(NUMBERS)) if (row.record[k] != null && saved[k] != null && String(row.record[k]) !== String(saved[k])) out.push(`Its ${name} is ${saved[k]}, and the book has ${row.record[k]}.`);
  }
  // With parts, those are the thing, and what stands before them is a picture of it. A creature is its numbers and its parts.
  if (!found.length && kind !== 'monster') lost.push(...lostWords((kind === 'spell' && row.record?.text) || row.text, wordsOf(saved)));
  if (lost.length) out.push(`Some of its words are not in it, such as ${listed([...new Set(lost)].slice(0, 3).map((w) => `"${w}"`))}.`);
  return out;
}

/* ------------------------------------------------------------------ */
/* what works                                                          */
/* ------------------------------------------------------------------ */

const OFTEN = /\b(?:once|twice|(?:one|two|three|four|five) times?) (?:an?|per|each|every|between) (?:short or long |short |long )?(?:rest|day)s?\b/i;
/** The parts of a saved record with their rules, as the sheet has them: only a subclass is given counters from its words (store.js). */
function partsOf(record) {
  if (!record.kind || record.kind === 'subclass') return enlivened(record).features || [];
  if (record.kind === 'feat') return [{ name: record.name, text: record.text, effects: record.rule?.effects }];
  return record.features || record.traits || [];
}
/** The parts of a record that can be used so often and no more, and have nothing to count that with. */
export function uncounted(record) {
  return partsOf(record).filter((f) => f && (usesIn(String(f.text || '')) || OFTEN.test(String(f.text || '')))
    && !(f.effects || []).some((e) => e && (e.type === 'resource' || e.cost?.resource || e.card?.pays?.length))).map((f) => f.name);
}

/** How a saved spell is cast: 'numbers', 'words' when there is nothing to roll in it, or 'unsure'. */
export const spellWorks = (r) => (r.how && !r.how.words ? 'numbers' : r.how || !asksForARoll(r.text) ? 'words' : 'unsure');

/* ------------------------------------------------------------------ */
/* the six steps                                                       */
/* ------------------------------------------------------------------ */

/** `fine`: it is said, and there is nothing for anybody to do. */
const row = (x, why) => ({ name: x.name, kind: x.kind, index: x.index, id: x.saved?.id ?? null, why });
const GONE = 'It was in the library after "Add all", and it is not there now.';
const step = (key, title, state, say, rows = []) => ({ key, title, state, say, rows });

/**
 * `book`: { report, stale, gone, added }. `things`: every one the book has and the library can take, as
 * { kind, name, index, row, saved, taken, why, classes, cannot, noMain }:
 *   saved    the record of it in the library, from this book, or null
 *   taken    in words, who has its name already: the rules, or another book
 *   why      what stops it from being added, as the last "Add all" or the reading said
 *   was      that the last "Add all" had it in the library: then it is lost when it is not there now
 *   cannot   of a saved subclass, why the measure of balance cannot play it, or null
 *   unseen   that this is only because no fight shows what it does: nobody can mend that
 *   nobody   of a saved spell, why no hero can choose it, or null
 *   noMain   of a saved class, that it does not say its main ability
 * → [{ key, title, state, say, rows: [{ name, kind, index, id, why }] }]
 */
export function standing(book, things) {
  const { report = {}, added = null } = book;
  const saved = things.filter((x) => x.saved);
  const taken = things.filter((x) => !x.saved && x.taken);
  const out = [];

  // 1. What the reader made of the pages.
  const kinds = new Set(things.map((x) => x.kind)).size;
  const c = report.contents;
  const read = [...(c?.missed || []).map((x) => ({ name: x.name, kind: 'subclass', index: null, id: null, why: `The book's own list of contents has it${x.page ? `, on page ${x.page}` : ''}, and it was not found.` })),
    ...(c?.other || []).map((x) => ({ name: x.name, kind: 'subclass', index: null, id: null, why: `It was found under ${x.class || 'no class'}, and the contents list it under ${x.listed}.` }))];
  out.push(step('read', 'Read', !things.length ? 'cannot' : book.stale || read.length ? 'you' : 'done',
    [things.length ? `${many(things.length, ['thing', 'things'])} in ${many(kinds, ['list', 'lists'])}.` : 'Nothing was found in it that the library can take.',
      Number.isFinite(report.share) ? `${report.share}% of its words are in no list.` : '',
      c ? `Of ${many(c.listed, ['subclass', 'subclasses'])} in its contents, ${c.same} ${c.same === 1 ? 'was' : 'were'} found as listed.` : '',
      book.stale ? 'It was read by an older reader. Read it again.' : book.gone ? 'It was read by an older reader, and its PDF is no longer here.' : ''].filter(Boolean).join(' '), read));

  // 2. What was saved, held against the page.
  const part = saved.map((x) => [x, notInIt(x.kind, x.row, x.saved)]).filter(([, l]) => l.length);
  const lost = things.filter((x) => !x.saved && !x.taken && x.was);
  out.push(step('back', 'Read back', !saved.length && !lost.length ? 'not' : part.length || lost.length ? 'you' : 'done',
    saved.length || lost.length ? `${saved.length - part.length} whole, ${part.length} partly, ${lost.length} lost.` : 'Nothing of it is in the library yet.',
    [...part.map(([x, l]) => row(x, l.join(' '))), ...lost.map((x) => row(x, GONE))]));

  // 3. Names that somebody has already.
  out.push(step('names', 'Names', !things.length ? 'not' : taken.length ? 'you' : 'done',
    taken.length ? `${many(taken.length, ['name', 'names'])} that the library or the rules have already. ${taken.length === 1 ? 'It was' : 'They were'} not added.` : 'No name of it was taken.', taken.map((x) => row(x, x.taken))));

  // 4. What is in the library.
  const left = things.filter((x) => !x.saved && !x.taken);
  out.push(step('library', 'In the library', !things.length || (!saved.length && !added) ? 'not' : left.length ? 'you' : 'done',
    !things.length ? 'There is nothing to add.' : `${saved.length} of ${things.length} saved.${added?.copy ? ' A copy of your library was made first.' : ''}`,
    saved.length || added ? left.map((x) => row(x, x.was ? GONE : x.why || 'It was not added yet.')) : []));

  // 5. What of it works.
  out.push(works(saved));

  // 6. The DM's own.
  const subs = saved.filter((x) => x.kind === 'subclass');
  const tuned = subs.filter((x) => x.balanced).length;
  out.push(step('balance', 'Balance', !subs.length ? 'not' : tuned === subs.length ? 'done' : 'not',
    !subs.length ? 'There is no subclass of it in the library to measure.'
      : tuned ? `${tuned} of ${many(subs.length, ['subclass', 'subclasses'])} ${tuned === 1 ? 'has' : 'have'} balanced numbers.` : 'It is yours to start, with "Balance all". Nothing is changed by looking.'));
  return out;
}

function works(saved) {
  if (!saved.length) return step('works', 'Works', 'not', 'Nothing of it is in the library yet.');
  const of = (kind) => saved.filter((x) => x.kind === kind);
  const say = [];
  const all = new Map();      // one line for each thing, whatever there is to say of it
  const tell = (x, why, fine = false) => {
    const had = all.get(x);
    all.set(x, { ...row(x, had ? `${had.why} ${why}` : why), ...(fine && (!had || had.fine) ? { fine: true } : {}) });
  };
  const waits = new Set();    // subclasses whose class is named already
  const spells = of('spell');
  if (spells.length) {
    const how = new Map(spells.map((x) => [x, spellWorks(x.saved)]));
    const n = (w) => spells.filter((x) => how.get(x) === w).length;
    const looked = spells.filter((x) => x.saved.look?.length && how.get(x) === 'numbers').length;
    say.push(`Spells: ${n('numbers')} of ${spells.length} with numbers${n('words') ? `, ${n('words')} with nothing to roll` : ''}${n('unsure') ? `, ${n('unsure')} not understood` : ''}.`);
    if (looked) say.push(`${looked} ${looked === 1 ? 'was' : 'were'} read by the app and nobody has looked ${looked === 1 ? 'it' : 'them'} over yet.`);
    for (const x of spells) {
      if (how.get(x) === 'unsure') tell(x, 'Its words ask for a roll that the app could not read, so it is cast as its words.');
      if (!x.saved.classes?.length) tell(x, 'It is for no class, so it is on the list of every class.');
      if (x.nobody) tell(x, x.nobody);
    }
  }
  const classes = of('class');
  if (classes.length) {
    const no = classes.filter((x) => x.noMain);
    for (const x of no) for (const s of of('subclass')) if (String(s.saved.class).toLowerCase() === x.saved.id) waits.add(s);
    say.push(`Classes: ${classes.length - no.length} of ${classes.length} say their main ability.`);
    no.forEach((x) => tell(x, 'It does not say its main ability, so none of its subclasses can be measured.'));
  }
  const subs = of('subclass');
  if (subs.length) {
    const no = subs.filter((x) => x.cannot);
    say.push(`Subclasses: ${subs.length - no.length} of ${subs.length} can be measured.`);
    for (const x of no) if (!waits.has(x)) tell(x, x.cannot, Boolean(x.unseen));
  }
  let free = 0;
  for (const x of saved) {
    if (!['subclass', 'class', 'species', 'feat'].includes(x.kind)) continue;
    const names = uncounted(x.saved);
    free += names.length;
    if (names.length) tell(x, `Can be used only so often, and nothing counts it: ${few(names)}.`);
  }
  if (free) say.push(`${many(free, ['feature', 'features'])} with limited uses and no counter.`);
  if (!say.length) say.push(`${listed([...new Set(saved.map((x) => x.kind))].map((k) => many(of(k).length, NAMES[k])))}, with nothing that has to be worked out.`);
  const rows = [...all.values()].sort((a, b) => Number(Boolean(a.fine)) - Number(Boolean(b.fine)));
  return step('works', 'Works', rows.some((r) => !r.fine) ? 'you' : rows.length ? 'cannot' : 'done', say.join(' '), rows);
}

/** One line for the whole book: how many things need somebody, each counted once, or that it is in good order. */
export function inShort(steps) {
  const need = new Set(steps.filter((s) => s.state === 'you').flatMap((s) => (s.rows.some((r) => !r.fine) ? s.rows.filter((r) => !r.fine).map((r) => `${r.kind}|${r.index}|${r.name}`) : [s.key])));
  return need.size ? `${many(need.size, ['thing needs', 'things need'])} you` : steps.every((s) => ['done', 'cannot'].includes(s.state) || s.key === 'balance') ? 'In good order' : 'Not added yet';
}
