/**
 * Putting right what was read: the head of a subclass, the words of one
 * feature, and a monster, an item or a spell. What is typed goes into the
 * record at once, so a redraw or a refused save loses none of it.
 */

import { cap, el, md, toast } from '../core/store.js';
import { db, notSaved } from '../core/db.js';
import { slug } from '../core/rules2024.js';
import { CLASS_NAMES, firstLevel, idFor, levelGaps } from './reader.js';
import { reguess } from './rules.js';
import { changeCopies, giveItem, itemBench, itemWrong, openItem, reread } from './item-bench.js';
import { suggestForItem } from './item-rules.js';

/** Kinds nothing in the app can use yet. Saying so is better than saving something dead. */
export const DEAD_WORDS = {
  species: { called: 'species', say: 'is a species. Build cannot use a species of your own yet, so it cannot be saved here.' },
  background: { called: 'background', say: 'is a background. Build cannot use a background of your own yet, so it cannot be saved here.' },
  feat: { called: 'feat', say: 'is a feat. Build cannot use a feat of your own yet, so it cannot be saved here.' },
  class: { called: 'whole class', say: 'is a whole class. Build cannot use a class of your own yet, only a subclass for one of the twelve, so it cannot be saved here.' },
};
const KIND_NAMES = { subclass: 'Subclass', monster: 'Monster', 'magic-item': 'Magic item', spell: 'Spell' };

// Leaving a field by pressing a button must not redraw the button away under the
// finger: what follows a change waits until the press is over.
let pressed = false;
let waiting = null;
const settled = () => { pressed = false; const fn = waiting; waiting = null; if (fn) setTimeout(fn, 30); };
document.addEventListener('pointerdown', () => { pressed = true; }, true);
for (const over of ['pointerup', 'pointercancel']) document.addEventListener(over, settled, true);
function afterPress(fn) { if (pressed) waiting = fn; else setTimeout(fn); }

/** The record has every letter already, so the redraw has nothing of its own to bring back. */
const typed = (fn) => (e) => { e.target.defaultValue = e.target.value; fn(e); };

let n = 0;
const field = (label, input, wide = false) => {
  const id = `hb-f${n += 1}`;
  input.id = id;
  return el('div', { class: `field${wide ? ' is-wide' : ''}` }, el('label', { for: id }, label), input);
};
const select = (options, value, onChange, keep) => {
  const s = el('select', { 'data-keep': keep, onChange: (e) => onChange(e.target.value) },
    options.map(([v, label]) => el('option', { value: v, selected: String(v) === String(value) }, label)));
  s.value = String(value);
  return s;
};

/* ------------------------------------------------------------------ */
/* the head                                                            */
/* ------------------------------------------------------------------ */

export function rename(brew, name) {
  brew.name = name;
  if (brew._saved) return;
  // Under its old name it is the one it was; under another it is another one.
  brew.id = name === brew._was.name && brew._id ? brew._id : idFor(name);
  if (!brew._blank && brew.id !== brew._uid) brew.pageId ||= brew._uid;
}

/** Name, class, kind and edition. `readAs` is there when the page can be read as something else. */
export function headFields(brew, { draw, readAs = null }) {
  const at = `head:${brew._uid}`;
  const asked = brew._asked && !brew.class;
  const name = el('input', { type: 'text', value: brew.name, 'data-keep': `${at}:name`, maxlength: '120', class: 'hb-name',
    onInput: typed((e) => rename(brew, e.target.value)), onChange: () => afterPress(draw) });
  const cls = select([...(brew.class ? [] : [['', 'Choose the class']]), ...CLASS_NAMES.map((c) => [c, cap(c)])], brew.class || '', (v) => {
    brew.class = v || null;
    // Levels nobody wrote down begin where this class gets its subclass.
    const start = firstLevel(v, brew.ruleset);
    if (brew.features.every((f) => f._guess)) for (const f of brew.features) f.level = start;
    draw();
  }, `${at}:class`);
  cls.classList.add('hb-class');
  if (asked) cls.setAttribute('aria-invalid', 'true');
  const box = el('div', { class: 'hb-head' }, field('Name', name),
    field('Class', cls), field('Edition', select([['2014', '2014'], ['2024', '2024']], brew.ruleset || '2014', (v) => { brew.ruleset = v; draw(); }, `${at}:rules`)),
    readAs ? field('What it is', select(Object.entries(KIND_NAMES), 'subclass', readAs, `${at}:kind`)) : null);
  const say = !brew.class ? `${brew._otherClass ? `The page names ${brew._otherClass}, which is not one of the twelve classes here. ` : 'The page does not say which class this is for. '}Choose one, or no hero can pick it in Build.`
    : brew._was && brew._classSure === false && brew.class === brew._was.class ? `The class is a guess from the words on the page. Is it ${cap(brew.class)}?` : '';
  return [box, brew._blank && !brew.class ? null : say && el('p', { class: 'is-warn hb-ask' }, say)].filter(Boolean);
}

/** What has to be there before a save, and where to put the cursor. */
export function missing(brew) {
  const nameless = brew.features.find((f) => !f.name.trim());
  if (!brew.name.trim()) return { say: 'Give the subclass a name first.', at: '.hb-name' };
  if (!brew.class) return { say: `Choose the class of ${brew.name} first. Without it no hero can pick it.`, at: '.hb-class' };
  if (!brew.features.length) return { say: 'There is no feature in it yet. Add one first.', at: '.hb-add' };
  if (nameless) return { say: 'One feature has no name yet.', at: `[data-keep="words:${brew._uid}:${nameless._key || nameless._new}:name"]`, feature: nameless };
  return null;
}

/* ------------------------------------------------------------------ */
/* the words of a feature                                              */
/* ------------------------------------------------------------------ */

let fresh = 1;
export const newFeature = (brew, more = {}) => ({ id: '', level: brew.features.at(-1)?.level || firstLevel(brew.class, brew.ruleset), name: '', text: '', html: '', terms: [], costs: [],
  effects: [], mappingStatus: 'unmapped', suggestions: [], _new: `new${fresh++}`, _edit: true, ...more });
/** Its own name for its place on the screen, whatever is typed in it. */
export const placeOf = (f, key) => f._key || f._new || key;

/** One after the other keeps what stands in both. */
export function join(brew, i) {
  const [above, f] = [brew.features[i - 1], brew.features[i]];
  above.text = [above.text, `**${f.name}.** ${f.text}`].filter(Boolean).join('\n\n');
  above.suggestions = [...(above.suggestions || []), ...(f.suggestions || []).filter((s) => s.own || s.on || s.opened).map(({ opened, ...s }) => ({ ...s, own: true, on: s.on ?? true }))];
  brew.features.splice(i, 1);
  above._guess = false;
}

export function split(brew, i, at) {
  const f = brew.features[i];
  const [head, tail] = [f.text.slice(0, at).trim(), f.text.slice(at).trim()];
  if (!head || !tail) return null;
  // "**Second Wind.** You can ..." and a short first line are the name of the new one.
  const name = /^\*\*([^*\n]{2,80}?)[.:]?\*\*[.:]?\s*/.exec(tail) || /^([^\n.]{2,60})[.:]?\n+/.exec(tail);
  const made = newFeature(brew, { level: f.level, name: name ? name[1].trim() : '', text: name ? tail.slice(name[0].length).trim() : tail });
  f.text = head;
  brew.features.splice(i + 1, 0, made);
  reguess(brew, f);
  reguess(brew, made);
  return made;
}

export function wordsForm(brew, f, place, { draw, redrawAt, i }) {
  const at = `words:${brew._uid}:${place}`;
  const button = (label, onClick, extra = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...extra }, label);
  const called = f.name || 'the new feature';
  if (!f._edit) {
    return el('div', { class: 'btnrow hb-words' }, button('Change name, level or text', () => { f._edit = true; redrawAt(`${at}:name`); }, { 'data-at': `${at}:edit`, 'aria-label': `Change the name, level or text of ${called}` }));
  }
  const text = el('textarea', { rows: '7', 'data-keep': `${at}:text`, onInput: typed((e) => { f.text = e.target.value; f._typed = true; }),
    onChange: () => { if (f._typed) { f._typed = false; reguess(brew, f); afterPress(draw); } } }, f.text);
  return el('div', { class: 'hb-words-form' }, el('div', { class: 'hb-head' },
    field('Name of the feature', el('input', { type: 'text', value: f.name, maxlength: '120', 'data-keep': `${at}:name`, onInput: typed((e) => { f.name = e.target.value; if (!f._key) f.id = slug(f.name) || 'feature'; }) })),
    field('Level', select(Array.from({ length: 20 }, (_, x) => [x + 1, String(x + 1)]), f.level, (v) => { f.level = Number(v); f._guess = false; draw(); }, `${at}:level`)),
    field('Text', text, true)),
  el('div', { class: 'btnrow' },
    button('Done', () => {
      if (f._typed) reguess(brew, f);
      Object.assign(f, { _edit: false, _typed: false });
      brew.features = brew.features.map((x, k) => ({ x, k })).sort((a, b) => a.x.level - b.x.level || a.k - b.k).map((o) => o.x);
      redrawAt(`${at}:edit`);
    }, { class: 'act small', 'aria-label': `Done with ${called}` }),
    button('Split at the cursor', () => {
      const made = split(brew, i, text.selectionStart);
      if (!made) { toast('Put the cursor in the text where the next feature begins, then press this again.', 'warn'); text.focus(); return; }
      redrawAt(`words:${brew._uid}:${made._new}:name`);
    }, { 'aria-label': `Split ${called} at the cursor` }),
    i > 0 ? button('Join with the one above', () => {
      const above = brew.features[i - 1];
      join(brew, i);
      reguess(brew, above);
      redrawAt(`words:${brew._uid}:${placeOf(above, above.id)}:edit`);
      toast(`${called} is now part of ${above.name}`, 'ok');
    }, { 'aria-label': `Join ${called} with ${brew.features[i - 1].name || 'the one above'}` }) : null,
    button('Remove', () => {
      brew.features.splice(i, 1);
      brew._taken = { f, i };
      draw();
      document.querySelector('.hb-undo')?.focus();
    }, { 'aria-label': `Remove ${called}` })));
}

/** What the reader could not place, and levels that no feature has: said, shown, and one press from being a feature. */
export function leftRows(brew, { draw, redrawAt }) {
  const left = brew._left || [];
  const gaps = levelGaps(brew);
  if (!left.length && !gaps.length) return [];
  const small = (label, onClick, extra = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...extra }, label);
  const box = el('div', { class: 'hb-left' });
  for (const g of gaps) {
    const f = brew.features[g.at];
    box.append(el('div', { class: 'hb-found is-warn' }, el('span', { class: 'hb-info' }, `The text of ${f.name || 'one feature'} names level ${g.level}, and no feature has that level: "${g.words}". There may be two features in one.`),
      small('Look at it', () => { f._edit = true; redrawAt(`words:${brew._uid}:${placeOf(f, f.id)}:text`); }, { 'aria-label': `Look at ${f.name || 'it'}, which names level ${g.level}` })));
  }
  if (!left.length) return [box];
  // Something that reads like a rule is shown at once. A greeting can wait behind a press.
  const rules = left.some((x) => x.level || /\byou (?:gain|can|have|learn|know|add|take|deal)\b/i.test(x.text));
  box.append(el('details', { 'data-keep': `left:${brew._uid}`, open: rules || !brew.features.length, 'data-opened': String(rules || !brew.features.length) },
    el('summary', {}, el('span', { class: rules ? 'is-warn' : '' }, `${left.length === 1 ? 'One part' : `${left.length} parts`} of the text ${left.length === 1 ? 'is' : 'are'} in no feature.`), ' Add what belongs to the subclass.'),
    left.map((x) => {
      const called = x.name || x.text.slice(0, 40);
      const away = () => { brew._left = brew._left.filter((y) => y !== x); };
      return el('div', { class: 'hb-found' }, el('div', { class: 'hb-info' }, x.name ? el('strong', {}, `${x.name}${x.level ? ` (level ${x.level})` : ''}`) : null, el('div', { html: md(x.text) })),
        small('Add as a feature', () => {
          const f = newFeature(brew, { name: x.name || '', text: x.text, level: x.level || firstLevel(brew.class, brew.ruleset), _guess: !x.level });
          f.id = slug(f.name) || 'feature';
          const at = brew.features.findLastIndex((y) => y.level <= f.level);
          brew.features.splice(at + 1, 0, f);
          reguess(brew, f);
          away();
          redrawAt(`words:${brew._uid}:${f._new}:name`);
        }, { 'aria-label': `Add as a feature: ${called}` }),
        small('Leave it out', () => { away(); draw(); }, { 'aria-label': `Leave out: ${called}` }));
    })));
  return [box];
}

export function underFeatures(brew, { draw, redrawAt }) {
  const row = el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small hb-add', onClick: () => {
    const f = newFeature(brew);
    brew.features.push(f);
    redrawAt(`words:${brew._uid}:${f._new}:name`);
  } }, 'Add a feature by hand'));
  if (brew._taken) {
    const { f, i } = brew._taken;
    row.append(el('button', { type: 'button', class: 'act ghost small hb-undo', onClick: () => {
      brew.features.splice(i, 0, f);
      brew._taken = null;
      draw();
    } }, `Put ${f.name || 'the feature'} back`));
  }
  return row;
}

/** A subclass with nothing in it but what a person writes. */
export function blankBrew() {
  const brew = { id: '', name: '', kind: 'subclass', class: null, ruleset: '2014', accent: null, flavor: { eyebrow: '', subtitle: '', quote: '', lede: [] }, features: [], spellTable: null, rollTables: [],
    designNotes: [], sourceFile: null, adapter: 'by hand', mapped: false, _blank: true };
  brew.features.push(newFeature(brew));
  return brew;
}

/* ------------------------------------------------------------------ */
/* monsters, items, spells                                             */
/* ------------------------------------------------------------------ */

const STORES = { monster: 'custom-monsters', 'magic-item': 'custom-items', spell: 'custom-spells' };
const num = (v) => (v.trim() === '' || !Number.isFinite(Number(v)) ? null : Number(v));
const FIELDS = {
  monster: [['ac', 'Armour class', num], ['hp', 'Hit points', num], ['speed', 'Speed'], ['cr', 'Challenge', (v) => { const m = /^(\d+)\s*\/\s*(\d+)$/.exec(v.trim()); return m ? m[1] / m[2] : num(v); }]],
  'magic-item': [['kind', 'Kind'], ['rarity', 'Rarity'], ['text', 'Text']],
  spell: [['level', 'Level, 0 for a cantrip', num], ['school', 'School'], ['castingTime', 'Casting time'], ['range', 'Range'], ['components', 'Components'], ['duration', 'Duration'], ['text', 'Text']],
};
const CALLED = { ac: 'armour class', hp: 'hit points', speed: 'speed', cr: 'challenge', kind: 'kind', rarity: 'rarity', text: 'text', level: 'level', school: 'school', castingTime: 'casting time',
  range: 'range', components: 'components', duration: 'duration', abilities: 'ability scores', actions: 'actions' };

export function contentRow(x, { draw, saved }) {
  const { record, kind } = x;
  const fields = FIELDS[kind];
  const gaps = fields.filter(([k]) => record[k] === null || record[k] === undefined || record[k] === '').map(([k]) => CALLED[k]);
  const about = { monster: `challenge ${record.crText ?? record.cr ?? 'not known'}, ${countWords(record)}`, 'magic-item': record.rarity || 'rarity not known',
    spell: record.level === 0 ? 'cantrip' : `level ${record.level ?? 'not known'}` }[kind];
  const item = kind === 'magic-item';
  if (item && x.open) openItem(x);
  const rules = item && !x.done ? (record.effects || suggestForItem(record).rules).length : 0;
  const live = rules ? ` ${rules} ${rules === 1 ? 'rule' : 'rules'} ${record.effects ? 'ticked' : 'found in it'}.` : '';
  const row = el('div', { class: 'hb-found' }, el('span', { class: 'chip' }, KIND_NAMES[kind]),
    el('span', { class: 'hb-info' }, `${record.name || 'No name yet'}: ${about}. ${x.done ? 'It is in your library.' : gaps.length ? `Not found: ${gaps.join(', ')}.` : x.had ? 'It is in your library. Saving changes it.' : 'It is not saved yet.'}${live}`),
    x.done ? null : el('button', { type: 'button', class: 'act ghost small', 'aria-expanded': String(Boolean(x.open)), 'aria-label': `Look at ${record.name || 'it'} and change it`, onClick: () => { x.open = !x.open; draw(); } }, x.open ? 'Close' : 'Look and change'),
    x.done && item ? el('button', { type: 'button', class: 'act small', 'aria-label': `Give ${record.name} to a hero`, onClick: () => giveItem(record) }, 'Give to a hero') : null,
    x.done || !x.leave ? null : el('button', { type: 'button', class: 'act ghost small', onClick: x.leave }, 'Leave it'),
    x.done ? null : el('button', { type: 'button', class: 'act small', 'aria-label': `Save ${record.name || 'it'}`, disabled: Boolean(x.busy), onClick: () => keep(x, { draw, saved }) }, 'Save'));
  if (!x.open || x.done) return row;
  x.uid ||= `x${n += 1}`;
  const form = el('div', { class: 'hb-words-form' }, el('div', { class: 'hb-head' }, [['name', 'Name'], ...fields].map(([k, label, as]) => {
    const long = k === 'text';
    const input = el(long ? 'textarea' : 'input', { 'data-keep': `${x.uid}:${k}`, ...(long ? { rows: '6' } : { type: 'text', value: record[k] === null || record[k] === undefined ? '' : k === 'cr' ? record.crText ?? record.cr : record[k] }),
      onInput: typed((e) => { record[k] = as ? as(e.target.value) : e.target.value; if (k === 'cr') record.crText = e.target.value.trim() || null; }), onFocus: () => { x.before = structuredClone(record); }, onChange: () => { if (item && x.before) { reread(x, x.before); x.before = structuredClone(record); } afterPress(draw); } }, long ? record.text || '' : null);
    return field(label, input, long);
  })));
  for (const [k, label] of [['traits', 'Traits'], ['actions', 'Actions'], ['bonusActions', 'Bonus actions'], ['reactions', 'Reactions'], ['legendaryActions', 'Legendary actions']]) {
    if (record[k]?.length) form.append(el('h4', {}, label), el('div', { html: md(record[k].map((a) => `**${a.name}.** ${a.text}`).join('\n\n')) }));
  }
  if (item) form.append(itemBench(x, { draw, at: x.uid }));
  return el('div', {}, row, form);
}

const countWords = (r) => { const c = ['traits', 'actions', 'bonusActions', 'reactions', 'legendaryActions'].reduce((a, k) => a + (r[k]?.length || 0), 0); return `${c} ${c === 1 ? 'trait or action' : 'traits and actions'}`; };

async function keep(x, { draw, saved }) {
  if (x.busy) return;
  const { record } = x;
  if (!String(record.name || '').trim()) { x.open = true; draw(); toast('Give it a name first.', 'warn'); return; }
  if (x.kind === 'magic-item') {
    // Nobody lets a rule count that they have not seen.
    if (!x.looked && (record.effects?.length || suggestForItem(record).rules.length)) { x.open = true; draw(); toast('Look over what the sheet will do, then save it.', 'info'); return; }
    const wrong = itemWrong(x);
    if (wrong) { x.open = true; draw(); toast(wrong, 'warn'); return; }
    // "None of these" is an answer, and is kept, or the next look would tick them all again.
    if (!record.effects?.length && !suggestForItem(record).rules.length) delete record.effects;
  }
  if (!x.had) record.id = idFor(record.name);
  x.busy = true;
  try {
    const got = x.had ? { made: await db.put(STORES[x.kind], record) } : await db.add(STORES[x.kind], record, { wait: 8000 });
    if (x.had) await changeCopies(x.had, record);
    else if (!got.made) {
      if (!window.confirm(`You have "${got.record.name || record.name}" already. Put this one in its place?`)) { x.busy = false; draw(); return; }
      await db.put(STORES[x.kind], record);
    }
    x.done = true;
    x.leave?.();
    toast(`Saved ${record.name}. ${{ monster: 'You find it in encounters.', 'magic-item': 'You find it among the magic items.', spell: 'You find it among the spells.' }[x.kind]}`, 'ok');
    await saved();
  } catch (err) {
    toast(notSaved(err), 'bad');
  }
  x.busy = false;
  draw();
}
