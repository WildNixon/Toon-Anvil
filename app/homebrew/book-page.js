/**
 * The page of one book in the library: "How this book stands". The counting is stands.js.
 *
 * It is worked out when the book is opened, from the lists of the book and the records of the library, and again
 * when one of them has changed. Nothing is saved here, and nothing is changed.
 *
 * homebrew-ui.js hands over what it has, with useBookPage().
 */
import { compendia, dataFile, db } from '../core/db.js';
import { el, getState, keeping, listsHere } from '../core/store.js';
import { isThatClass, useSpells, whyNoClass, whyNot } from './balance.js';
import { mappingStats } from './mapping.js';
import { NAMES, ORDER } from './addall.js';
import { mainAbilities } from '../sim/closest.js';
import { idFor } from './reader.js';
import { balancedNumbers } from './rules.js';
import { inShort, standing, STATES } from './stands.js';

let app = null;
/** { readFrom, readBook, savedOf, nobodyFor, asSaved, withOwn, open(doc, { kind, index, name, id }) } */
export const useBookPage = (tools) => { app = tools; };

const STORES = { spell: ['custom-spells', 'spells'], monster: ['custom-monsters', 'monsters'], magic_item: ['custom-items', 'magic-items'] };
const ORIGINS = { class: 'classes', species: 'species', background: 'backgrounds', feat: 'feats' };
const low = (s) => String(s ?? '').trim().toLowerCase();
const rest = () => new Promise((r) => { setTimeout(r, 0); });

/** The section that stands on the screen, by book: { node, again }. */
const shown = new Map();

/** Draw this section alone. The rest of the page has not changed, and somebody may be pressing a button of it. */
function redraw(document) {
  const at = shown.get(document);
  if (at?.node.isConnected) keeping(at.node.parentElement, () => at.node.replaceWith(at.again()));
}

/** What was worked out, by book: { of, steps, busy, error }. `of` is what it was worked out from. */
const known = new Map();

const bookOf = ({ source: s, sourceFile }) => (typeof s === 'string' ? s : s?.document || s?.title || String(sourceFile || '').replace(/\.pdf$/i, ''));
/** Is this record from that book? One that does not say where it is from is somebody's own. */
function isFrom(document, record) {
  const said = low(bookOf(record));
  const name = low(document);
  return said === name || said.startsWith(`${name}, page`);
}

/** Everything of the book that the library can take, beside what the library has of it. */
async function thingsOf(doc) {
  const { document } = doc;
  const { parseBlock } = await import('./parse-content.js');
  const homebrew = (getState().homebrew || []).filter((h) => h && !h._error);
  const read = async (kind) => (await app.readFrom(`/library/extracted/${encodeURIComponent(document)}/${kind}.json`)).json();
  const whys = new Map((doc.added?.left || []).map((x) => [`${x.kind}|${x.name}`, x.why]));
  const were = new Set(doc.added?.kept || []);
  const out = [];
  const met = new Set();
  const into = (kind, name, index, row, had, rules, why, more = {}, its = isFrom) => {
    const key = `${kind}|${had?.id || low(name)}`;
    const twice = met.has(key);
    met.add(key);
    const mine = had && !twice && its(document, had) ? had : null;
    const taken = twice ? 'The book has two of this name, and the first one counts.'
      : had && !mine ? `The library has one of this name already, ${bookOf(had) ? `from "${bookOf(had)}"` : 'and it does not say where it is from'}.`
        : !mine && rules ? 'The rules have one of this name.' : null;
    out.push({ kind, name, index, row, saved: mine, taken, was: were.has(`${kind}|${name}`), why: whys.get(`${kind}|${name}`) || why || null, ...(mine ? more : {}) });
  };
  for (const kind of ORDER) {
    if (kind === 'subclass' || !doc.other?.[kind]?.length) continue;
    const rows = await read(kind); // eslint-disable-line no-await-in-loop
    if (STORES[kind]) {
      const own = new Map((await db.list(STORES[kind][0])).filter((r) => !r._error).map((r) => [r.id, r])); // eslint-disable-line no-await-in-loop
      for (const [i, block] of rows.entries()) {
        if (i % 25 === 24) await rest(); // eslint-disable-line no-await-in-loop
        const parsed = parseBlock(kind, block, { source: { document, page: block.page } });
        const r = parsed.record;
        if (parsed.container) continue; // the heading over several, and none itself
        const why = !parsed.ok || !r ? `Not found in its words: ${(parsed.missing || []).join(', ') || 'what it is'}.` : null;
        const had = r && own.get(r.id);
        into(kind, block.title || r?.name || 'One without a name', i, block, had, false, why, had && kind === 'spell' ? { nobody: app.nobodyFor(had) } : {});
      }
    } else {
      const lists = listsHere()[ORIGINS[kind]] || [];
      for (const [i, row] of rows.entries()) {
        const id = idFor(kind === 'species' ? String(row.title).replace(/ traits$/i, '') : row.title || '');
        const had = homebrew.find((h) => h.kind === kind && (h.id === id || (kind === 'class' && isThatClass(row.title, h))));
        const rules = lists.some((x) => !x.custom && (x.id === id || idFor(x.name || '') === id));
        into(kind, row.title, i, row, had, rules, null, had && kind === 'class' ? { noMain: !mainAbilities(had).length } : {});
      }
    }
  }
  if (doc.subclasses?.length) {
    const subs = (await app.readBook(document)).map(({ rec, brew }) => ({ rec, brew, had: subclassOf(app.savedOf(brew)) }));
    // `title` is what a book read by an older version was called.
    const cannot = await unplayable(subs.flatMap((x) => x.had || []), document);
    subs.forEach(({ rec, brew, had }, i) => into('subclass', brew.name || rec.name, i, rec, had, null, null, had ? { ...(cannot.get(had.id) || { cannot: null }), balanced: balancedNumbers(had).length > 0 } : {},
      (_, h) => [document, rec.source?.document, rec.source?.title].filter(Boolean).includes(h.source?.document || bookOf(h))));
  }
  return out;
}

const subclassOf = (h) => (h && !h._error && h.features && (h.kind || 'subclass') === 'subclass' ? h : null);

/** Why each of these saved subclasses cannot be measured, in the words of "Balance all": a map by id, without those that can. */
async function unplayable(saved, document) {
  const out = new Map();
  if (!saved.length) return out;
  const [{ SIBLING }, { theCampaign }, { STANDARD }, c, file] = await Promise.all([import('../sim/tune.js'), import('../sim/judge.js'), import('../sim/measured.js'), compendia('spells'), dataFile('spell-mechanics.json')]);
  const campaign = await theCampaign(STANDARD);
  useSpells({ spells: c.spells, mechanics: file.mechanics, notCast: campaign.notCast?.spells });
  for (const item of app.withOwn(saved.map((b) => app.asSaved(b, document)), SIBLING)) {
    const why = whyNot(item.brew, SIBLING, item.own, campaign);
    // With a class and a rule of its own there is nothing to mend: the fights of the measure do not show it.
    if (why) out.set(item.id, { cannot: why, unseen: !whyNoClass(item.brew, SIBLING, item.own) && mappingStats(item.brew).mapped > 0 });
    await rest(); // eslint-disable-line no-await-in-loop
  }
  return out;
}

/** Which reading of the book this is, in one text: one that was read again is another, whatever it was before. */
const readingOf = (doc) => JSON.stringify([doc.stale, doc.gone, (doc.subclasses || []).map((s) => [s.id, s.name, s.class, s.features, s.pages]), ORDER.map((k) => (doc.other?.[k] || []).map((r) => [r.title, r.page, r.chars]))]);

async function work(doc, of) {
  const was = known.get(doc.document);
  // What was said of another reading is not shown while this one is counted.
  const mine = { of, steps: was?.of[0] === of[0] ? was.steps : null, busy: true };
  known.set(doc.document, mine);
  try {
    const report = await app.readFrom(`/library/extracted/${encodeURIComponent(doc.document)}/_report.json`).then((r) => r.json()).catch(() => ({}));
    mine.steps = standing({ report: report || {}, stale: doc.stale, gone: doc.gone, added: doc.added }, await thingsOf(doc));
  } catch (err) {
    mine.error = `It could not be counted: ${err.message}`;
  }
  mine.busy = false;
  if (known.get(doc.document) === mine) redraw(doc.document);
}

const LONG = 100;
const LOOK = { done: 'ok', you: 'warn', cannot: '', not: '' };

/**
 * The page, as nodes. `own` is the list of spells, monsters and items the screen holds: another one means that something was saved.
 * `waits`: a book is being added, and the library changes at every thing of it, so it is counted when that is over.
 */
export function bookPage(doc, own, waits = false) {
  const of = [readingOf(doc), getState().homebrew, own, doc.added?.at];
  const had = known.get(doc.document);
  // One count at a time: when it ends the screen is drawn, and what has changed since is seen then.
  if (!waits && !had?.busy && !had?.of.every((x, i) => x === of[i])) work(doc, of);
  const was = known.get(doc.document) || {};
  const busy = waits || was.busy;
  const box = el('section', { class: 'hb-stands', 'aria-label': `How ${doc.document} stands`, 'aria-busy': busy ? 'true' : 'false' },
    el('h4', {}, 'How this book stands', was.steps ? el('span', { class: 'muted' }, busy ? ': counting again...' : `: ${inShort(was.steps)}`) : null));
  shown.set(doc.document, { node: box, again: () => bookPage(doc, own, waits) });
  if (was.error) { box.append(el('p', { role: 'status' }, was.error), busy ? null : el('button', { type: 'button', class: 'act ghost small', onClick: () => { known.delete(doc.document); redraw(doc.document); } }, 'Count again')); return box; }
  if (!was.steps) { box.append(el('p', { class: 'muted', role: 'status' }, waits ? 'It is counted when the book has been added.' : 'Counting...')); return box; }
  box.append(el('ol', {}, was.steps.map((s) => el('li', { 'data-step': s.key, 'data-state': s.state },
    el('strong', {}, s.title), el('span', { class: 'hb-stands-say' }, s.say), el('span', { class: `chip ${LOOK[s.state]}` }, STATES[s.state]),
    s.rows.length ? el('details', { 'data-keep': `stands:${doc.document}:${s.key}`, 'data-opened': 'false' }, el('summary', { 'aria-label': `${s.title}: show ${s.rows.length === 1 ? 'the one thing' : `the ${s.rows.length} things`}` }, `Show ${s.rows.length === 1 ? 'it' : `the ${s.rows.length}`}`),
      el('ul', {}, s.rows.slice(0, LONG).map((x) => el('li', {}, el('span', {}, el('strong', {}, x.name), ` (${NAMES[x.kind][0]}): ${x.why}`), toIt(doc, x))),
        s.rows.length > LONG ? el('li', { class: 'muted' }, `And ${s.rows.length - LONG} more.`) : null)) : null))));
  return box;
}

/** The button that leads to the thing itself: the saved one, or else the page of the book. Nothing in the app opens one saved item. */
function toIt(doc, x) {
  if (x.index === null || (x.kind === 'magic_item' && x.id)) return null;
  return el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Open ${x.name}`, onClick: () => app.open(doc, x) }, 'Open');
}
