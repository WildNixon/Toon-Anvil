/**
 * "Make a count of your own", on the page Mechanics: the DM's form for what
 * the table counts. It asks in plain words, and what it writes is one record
 * of `tableRules.own` (core/trackers.js says what the fields mean).
 *
 * A rule in words is the short form of it: a name, and what the table does. The
 * app says it and plays none of it.
 *
 * Four kinds of count come out of the long one: a count of each hero, one of the whole
 * table, one of a thing in somebody's pack that grows, and points that a
 * player spends. The first two and the third are moved by the DM.
 *
 * NO FORMULA IS TYPED. What a height does is picked out of a short menu. A
 * rule that came in a file may do more than the form can show: that is kept
 * as it is, and said.
 *
 * What is typed is a draft here. Nothing is saved before the press.
 */

import { el, inWords } from '../../core/store.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { mayBeSecret, wordsMost } from '../../core/tablerules.js';
import { isVeiled } from '../../core/veil.js';
import { COUNT_MOST, effectSays, heights, MENU, topOf } from '../../core/trackers.js';

const RESIST = 'resistance';
const HEIGHTS_MOST = 12;
export const BACK = { short: 'At a short rest', long: 'At a long rest', level: 'With a new level', never: 'Never' };

/* ------------------------------------------------------------------ */
/* the draft, and the record                                           */
/* ------------------------------------------------------------------ */

/** An effect of the menu as the form holds it, or null. */
const picked = (e) => {
  if (e?.type === RESIST && e.types?.length === 1) return { type: RESIST, value: e.types[0] };
  return e && MENU.some((m) => m.type === e.type) && Number.isFinite(e.value ?? e.each) ? { type: e.type, value: e.value ?? e.each } : null;
};
/** The first effect the menu knows is shown, and the rest is carried along untouched. */
function apart(rules, each) {
  const all = Array.isArray(rules) ? rules : [];
  const at = all.findIndex((e) => (each ? Number.isFinite(e?.each) && !Number.isFinite(e.value) : !Number.isFinite(e?.each)) && picked(e));
  return { does: at < 0 ? null : picked(all[at]), rest: all.filter((_, i) => i !== at) };
}

/** Whether more may come is told to a bearer in the words of the thing, and nowhere else. */
const MORE = 'It can become more.';

/** What the form starts with: a rule that is there, a ready one to make one like it, or nothing but a name. */
export function draftOf(record = {}, { id = null, like = null } = {}) {
  if (record.kind === 'words') {
    const { hush, ...rest } = record;
    return { id, like: like || record.like || null, words: true, name: record.name || '', says: record.says || '', secret: hush === true, thing: null, record: rest };
  }
  const spent = record.whose === 'player';
  const point = apart(record.rules, true);
  return {
    id, like: like || record.like || null, on: record.on || 'hero', spent, name: record.name || '', says: (record.says || '').replace(MORE, '').trim(),
    top: record.range ? topOf(record) : spent ? 3 : 10, starts: Number.isInteger(record.starts) ? record.starts : 0, back: record.back || 'long',
    long: record.lowers?.find((x) => x.at === 'long')?.by || 0, day: record.lowers?.find((x) => x.at === 'day')?.by || 0,
    each: point.does, rest: point.rest,
    steps: heights(record).map((s) => { const { does, rest } = apart(s.rules, false); return { from: s.from, says: s.says || '', does, rest, level: s.level || 0 }; }),
    more: (record.says || '').includes(MORE), secret: record.hush === true, thing: null, record,
  };
}

const effectOf = (d, each) => (!d ? [] : [d.type === RESIST ? { type: RESIST, types: [d.value] } : { type: d.type, [each ? 'each' : 'value']: d.value }]);
const isWhole = (n) => Number.isInteger(n) && n >= 0;

/** The record this draft makes. What the form has no field for stays as it came. */
export function recordFrom(d) {
  if (d.words) {
    const was = d.record || {};
    return { ...was, ...(d.id ? { id: d.id } : {}), ...(d.like ? { like: d.like } : {}), name: d.name.trim(), says: d.says.trim(), kind: 'words',
      family: was.family || 'table', source: was.source || { from: 'own' }, carried: was.carried || 'table' };
  }
  const { lowers, rules, steps, starts, back, shape, hush, ...old } = d.record || {};
  const out = { ...old, ...(d.id ? { id: d.id } : {}), ...(d.like ? { like: d.like } : {}), name: d.name.trim(), says: `${d.says.trim()}${d.on === 'item' && d.more && !d.spent ? ` ${MORE}` : ''}`.trim(), kind: 'tracker',
    family: old.family || (d.on === 'item' ? 'magic-items' : 'minds'), source: old.source || { from: 'own' }, on: d.spent ? 'hero' : d.on, whose: d.spent ? 'player' : 'dm' };
  if (!d.id) delete out.id;
  if (d.spent) {
    return { ...out, shape: 'points', range: [0, d.top], starts: d.top, back: d.back, carried: 'press' };
  }
  const sorted = [...d.steps].sort((a, b) => a.from - b.from);
  // How many heights a thing has is not told by its record: a player is sent the top.
  out.range = [0, d.on === 'item' ? COUNT_MOST : d.top];
  out.starts = d.on === 'item' ? 0 : d.starts;
  const point = [...effectOf(d.on === 'item' ? null : d.each, true), ...d.rest];
  if (point.length) out.rules = point;
  if (sorted.length) {
    out.steps = sorted.map((s) => { const does = [...effectOf(s.does, false), ...s.rest];
      return { from: s.from, says: s.says.trim(), ...(does.length ? { rules: does } : {}), ...(d.on === 'item' && s.level ? { level: s.level } : {}) }; });
  }
  const falls = d.on === 'item' ? [] : [['long', d.long], ['day', d.day]].filter(([, by]) => by > 0).map(([at, by]) => ({ at, by }));
  if (falls.length) out.lowers = falls;
  const does = point.length || sorted.some((s) => s.does || s.rest.length);
  out.carried = does ? 'press' : 'table';
  return out;
}

/** Is this thing still in that pack, so that a rule can be given to it? */
export const hasThing = (heroes, { hero, item }) => heroes.some((h) => h?.id === hero && (h.inventory || []).some((it) => it.id === item && !isVeiled(it)));

/** What is still wrong with it, for the DM: words, or null. */
export function wrongWith(d) {
  if (!d.name.trim()) return 'Give it a name first.';
  if (d.words) return d.says.trim() ? null : 'Say in a few words what the table does.';
  if (!isWhole(d.top) || d.top < 1 || d.top > COUNT_MOST) return `It goes to a whole number from 1 to ${COUNT_MOST}.`;
  if (d.spent) return null;
  if (d.on !== 'item' && (!isWhole(d.starts) || d.starts > d.top)) return `It starts at a number from 0 to ${d.top}.`;
  const froms = d.steps.map((s) => s.from);
  const top = d.on === 'item' ? COUNT_MOST : d.top;
  if (froms.some((n) => !isWhole(n) || n < 1 || n > top)) return `A height begins at a number from 1 to ${top}.`;
  if (new Set(froms).size < froms.length) return 'Two heights begin at the same number.';
  if (d.steps.some((s) => !s.says.trim())) return 'Say in a few words what each height is.';
  if (d.on === 'item' && !d.steps.length) return 'Give it a height: what it becomes when it grows.';
  if (d.on === 'item' && !d.id && !d.thing) return 'Choose the thing.';
  return null;
}

/* ------------------------------------------------------------------ */
/* the page                                                            */
/* ------------------------------------------------------------------ */

const legend = (words, ...inside) => el('fieldset', { class: 'mech-setting' }, el('legend', {}, words), ...inside);
const field = (words, box, under = null) => el('label', { class: 'form-field' }, el('span', {}, words), box, under ? el('span', { class: 'fine muted' }, under) : null);

/**
 * The form. `d` is the draft, changed here. `changed()` is called when a number
 * or a word moved, `redraw()` when another field has to stand here.
 */
export function formPart(d, { heroes, changed, redraw }) {
  const text = (key, words, more = {}, under = null) => {
    const box = el(more.rows ? 'textarea' : 'input', { ...(more.rows ? {} : { type: 'text' }), maxlength: more.rows ? wordsMost(d.words ? 'words' : 'tracker') : 80, 'data-keep': `form:${key}`,
      ...more, ...(more.rows ? {} : { value: d[key] }), onInput: () => { d[key] = box.value; changed(); } });
    if (more.rows) box.defaultValue = d[key];     // what stands here at first was not typed: keeping() in store.js asks
    return field(words, box, under);
  };
  const number = (at, key, name, least, most, step = 1) => {
    const box = el('input', { type: 'number', class: 'is-short', min: least, max: most, step, value: at[key], 'aria-label': name, 'data-keep': `form:${name}`,
      onInput: () => { at[key] = box.value === '' ? NaN : Number(box.value); changed(); } });
    return box;
  };
  const radios = (name, now, options, pick) => el('div', { class: 'mech-options' }, Object.entries(options).map(([v, words]) =>
    el('label', {}, el('input', { type: 'radio', name: `form:${name}`, value: v, checked: now === v, 'data-keep': `form:${name}:${v}`, onChange: () => { pick(v); redraw(); } }), el('span', {}, words))));

  /** One effect: which, and how much. `at.does` or `d.each`. */
  const effect = (at, key, name) => {
    const things = d.on === 'item' ? [{ type: RESIST, says: 'Resistance to damage' }] : [];
    const what = el('select', { 'aria-label': `${name}: what it does`, 'data-keep': `form:${name}:what`, onChange: () => {
      const m = MENU.find((x) => x.type === what.value);
      at[key] = what.value === RESIST ? { type: RESIST, value: 'fire' } : m ? { type: m.type, value: m.step } : null;
      redraw();
    } }, el('option', { value: '' }, 'Words only'), [...MENU, ...things].map((m) => el('option', { value: m.type, selected: at[key]?.type === m.type }, m.says)));
    const m = MENU.find((x) => x.type === at[key]?.type);
    const pick = at[key]?.type === RESIST ? el('select', { 'aria-label': `${name}: which damage`, onChange: (e) => { at[key].value = e.target.value; changed(); } },
      DAMAGE_TYPES.map((t) => el('option', { value: t, selected: at[key].value === t }, t))) : null;
    const amounts = m ? el('select', { 'aria-label': `${name}: how much`, 'data-keep': `form:${name}:much`, onChange: (e) => { at[key].value = Number(e.target.value); changed(); } },
      Array.from({ length: (m.most - m.least) / m.step + 1 }, (_, i) => m.least + i * m.step).filter(Boolean)
        .map((n) => el('option', { value: n, selected: at[key].value === n }, n > 0 ? `+${n}` : `\u2212${-n}`))) : null;
    return el('span', { class: 'form-does' }, what, amounts, pick);
  };
  const kept = (rest) => (rest.length ? el('p', { class: 'fine muted' }, `It also does this, and that stays: ${inWords(rest.map((e) => effectSays(e) || 'something this form has no words for'))}.`) : null);

  if (d.words) {
    const more = d.record?.rules || [];
    return [text('name', 'What it is called', { placeholder: 'No resting in the Mire' }),
      text('says', 'What the table does', { rows: 9, placeholder: 'Say it as you would at the table.' }, 'The app says these words and plays nothing of them by itself.'),
      more.length ? kept(more) : null, d.id ? null : whoSees(d, redraw)].filter(Boolean);
  }
  const kinds = { hero: 'Each hero has one', table: 'The whole table has one', item: 'A thing in somebody\'s pack grows', spent: 'Points that each player spends' };
  const kind = d.spent ? 'spent' : d.on;
  const thing = d.on === 'item' && !d.spent;
  const out = [
    text('name', 'What it is called', { placeholder: thing ? 'Dawnpin wakes' : d.spent ? 'Luck' : 'Standing with the Harbour Guild' }),
    text('says', d.spent ? 'What using one does' : 'What it means', { rows: 2, placeholder: d.spent ? 'Say one true thing about this place.' : 'It rises when somebody helps them.' }),
    d.id ? null : legend('What is counted', radios('kind', kind, kinds, (v) => { d.spent = v === 'spent'; d.on = v === 'spent' ? 'hero' : v; if (d.spent) d.top = Math.min(d.top, 3); })),
  ];
  if (d.spent) {
    out.push(el('div', { class: 'form-row' }, field('How many', number(d, 'top', 'How many', 1, COUNT_MOST))),
      legend('They come back', radios('back', d.back, BACK, (v) => { d.back = v; })),
      el('p', { class: 'fine muted' }, 'The app counts them and bends no die by itself. The player and the table do what the words say.'));
    return out;
  }
  if (thing && !d.id) out.push(thingPart(d, heroes, changed));
  if (!thing) {
    out.push(el('div', { class: 'form-row' }, field('It goes from 0 to', number(d, 'top', 'It goes from 0 to', 1, COUNT_MOST)), field('It starts at', number(d, 'starts', 'It starts at', 0, COUNT_MOST))));
    out.push(legend('For each point', effect(d, 'each', 'For each point'), kept(d.rest)));
  }
  out.push(legend(thing ? 'What it becomes' : 'Heights',
    el('p', { class: 'fine muted' }, thing ? 'Each height is given by you, for a deed or a level. It counts while the thing is in use, and the heights below it go on counting.'
      : 'What it is called or what happens when it stands that high. A height goes on counting above it.'),
    ...d.steps.map((s, i) => {
      const name = `Height ${i + 1}`;
      const says = el('input', { type: 'text', maxlength: 200, value: s.says, placeholder: thing ? 'Awake: it glows near water' : 'Trusted: they lend you a boat', 'aria-label': `${name}: its words`, 'data-keep': `form:${name}:says`,
        onInput: () => { s.says = says.value; changed(); } });
      return el('div', { class: 'form-height' },
        el('div', { class: 'form-row' }, thing ? el('strong', {}, name) : field('From', number(s, 'from', `${name}: from which number`, 1, COUNT_MOST)),
          thing ? field('Can wake at level', number(s, 'level', `${name}: from which level`, 0, 20), '0: only by a deed') : null,
          el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Take ${name.toLowerCase()} away`, onClick: () => { d.steps.splice(i, 1); redraw(); } }, 'Take away')),
        says, effect(s, 'does', name), kept(s.rest));
    }),
    d.steps.length < HEIGHTS_MOST ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'form:add', onClick: () => {
      const last = Math.max(0, ...d.steps.map((s) => s.from || 0));
      d.steps.push({ from: Math.min(thing ? COUNT_MOST : d.top, last + (thing ? 1 : Math.max(1, Math.round(d.top / 4)))), says: '', does: null, rest: [], level: 0 });
      redraw();
    } }, 'Add a height') : null));
  if (!thing) {
    out.push(legend('It falls by itself', el('div', { class: 'form-row' }, field('At a long rest, by', number(d, 'long', 'At a long rest, by', 0, COUNT_MOST)),
      field('With each new day, by', number(d, 'day', 'With each new day, by', 0, COUNT_MOST))), el('p', { class: 'fine muted' }, `0: it does not.${d.on === 'table' ? ' Heroes who rest together are one night.' : ''}`)));
  } else {
    out.push(el('label', { class: 'mech-tick' }, el('input', { type: 'checkbox', checked: d.more, onChange: (e) => { d.more = e.target.checked; changed(); } }),
      el('span', {}, 'Tell its bearer that it can become more')));
  }
  if (!d.id) out.push(whoSees(d, redraw));
  return out;
}

/** Offered only where nobody could tell from a sheet that it is there. */
function whoSees(d, redraw) {
  const may = d.on !== 'item' && mayBeSecret(recordFrom(d));
  if (!may) d.secret = false;
  return legend('Who sees it', may ? el('div', { class: 'mech-options' }, [[false, 'The players see it'], [true, 'Only you see it']].map(([v, words]) =>
    el('label', {}, el('input', { type: 'radio', name: 'form:secret', checked: d.secret === v, 'data-keep': `form:secret:${v}`, onChange: () => { d.secret = v; redraw(); } }), el('span', {}, words))))
    : el('p', { class: 'fine muted' }, d.on === 'item' ? 'The players see it. It is a thing in their pack. A height that is not reached is not sent to them.'
      : 'The players see it, because it changes numbers on their sheets. With words only, you could keep it to yourself. A height that nobody has reached is not sent to them.'));
}

/** Which thing, in whose pack. */
function thingPart(d, heroes, changed) {
  const all = heroes.map((h) => [h, (h.inventory || []).filter((it) => it.id && !isVeiled(it))]).filter(([, things]) => things.length);
  if (!all.length) return el('p', { class: 'mech-no' }, 'No hero here has a thing in the pack.');
  const box = el('select', { 'data-keep': 'form:thing', onChange: () => {
    const [hero, item] = box.value.split('|');
    d.thing = box.value ? { hero, item } : null;
    changed();
  } }, el('option', { value: '' }, 'Choose one'), all.map(([h, things]) => el('optgroup', { label: h.name || 'Unnamed' }, things.map((it) =>
    el('option', { value: `${h.id}|${it.id}`, selected: d.thing?.item === it.id && d.thing.hero === h.id }, it.name)))));
  return field('Which thing', box);
}
