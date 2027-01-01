/**
 * The review of a whole class: its facts, its numbers by level, what it can
 * spend, what it chooses from, its magic and its features. Every field writes
 * into the bench record of class.js at once, so a redraw loses nothing.
 */

import { cap, el, listsHere } from '../core/store.js';
import { ABILITIES, ABILITY_NAMES, SKILLS } from '../core/rules2024.js';
import { afterPress, field, select, typed } from './correct.js';
import { partRow, placeOf, small, title } from './origin.js';
import { CASTS_AS, GREAT, MIND, borrowedSlots, benchedPart, cell, classWarns, columnsOn, countedOn, newColumn, newEntry, newFeature, newList, newPool, poolProblem } from './class.js';

const LEVELS = Array.from({ length: 20 }, (_, i) => i + 1);
const FEATS_AT = [4, 6, 8, 10, 12, 14, 16];
const rests = (p) => [['short', 'All on a short or long rest'], ['one', `${p.back > 1 ? p.back : 'One'} back on a short rest, all on a long rest`], ['long', 'All on a long rest']];
const CHANGES = [['never', 'Never'], ['level', 'One of them at each new level'], ['rest', 'After a long rest']];
const HOW = [['none', 'It does not cast'], ['as', 'It casts as a class of the rules does'], ['points', 'It pays for spells with what it can spend']];

const guess = () => el('small', { class: 'is-warn hb-guess' }, 'A guess');
const hint = (box, words) => { if (words) box.append(el('small', { class: 'muted' }, words)); return box; };
/** "2 from level 1, 3 from level 5" for the closed fold of a row of twenty. */
const stepWords = (c) => columnsOn({ columns: [{ ...c, name: c.name || 'x' }] })[0].steps.map(([l, n]) => `${String(n).replace(/^1(?=d)/, '')} from level ${l}`).join(', ') || 'No numbers yet';

/** @param hooks as originReview's, and `spells`: the DM's own ones */
export function classReview(o, hooks) {
  const { draw } = hooks;
  const at = `origin:${o._uid}`;
  const later = () => afterPress(draw);
  const classes = listsHere().classes.filter((c) => !c.custom);
  /** A text field that writes into `into[key]`. */
  const text = (into, key, keep, more = {}, seen = null) => el('input', { type: 'text', value: into[key] ?? '', maxlength: '300', autocomplete: 'off', 'data-keep': `${at}:${keep}`, ...more,
    onInput: typed((e) => { into[key] = e.target.value; seen?.(); }), onChange: later });
  const pick = (options, now, keep, onPick) => select(options, now ?? '', (v) => { onPick(v); draw(); }, `${at}:${keep}`);
  const tick = (label, on, keep, onPick) => el('label', { class: 'rule-check' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `${at}:${keep}`, onChange: (e) => { onPick(e.target.checked); draw(); } }), label);
  const ticks = (legend, rows, more = null) => el('fieldset', { class: 'field is-wide rule-checks' }, el('legend', {}, legend), el('div', {}, rows), more);
  const area = (label, key, rows, words) => hint(field(label, el('textarea', { rows, 'data-keep': `${at}:${key}`, onInput: typed((e) => { o[key] = e.target.value; }), onChange: later }, o[key] || ''), true), words);
  const said = (key, box) => { if (o._guess[key]) box.append(guess()); return box; };
  const twenty = (values, kind, keep, called) => el('div', { class: 'hb-levels' }, LEVELS.map((l, i) => el('label', {}, el('span', {}, String(l)),
    el('input', { type: 'text', inputmode: kind === 'die' ? 'text' : 'numeric', value: values[i], maxlength: '6', autocomplete: 'off', 'aria-label': `${called}, level ${l}`, 'data-keep': `${at}:${keep}:${l}`,
      ...(values[i] && cell(values[i], kind) === '' ? { 'aria-invalid': 'true' } : {}), onInput: typed((e) => { values[i] = e.target.value; }), onChange: later }))));
  const numbers = [['', 'Choose'], ...o.columns.filter((c) => c.kind === 'number').map((c) => [c.uid, c.name || 'A column with no name'])];
  const dice = o.columns.filter((c) => c.kind === 'die').map((c) => [c.uid, c.name || 'A column with no name']);
  const box = (heading, words, ...inside) => el('section', { class: 'hb-part' }, el('h4', {}, heading), words ? el('p', { class: 'muted' }, words) : null, ...inside);
  const gone = (some, x, called, then = null) => small('Remove', () => { some.splice(some.indexOf(x), 1); then?.(); draw(); }, { 'aria-label': `Remove ${called}` });
  const fold = (keep, sum, open, ...inside) => el('details', { class: 'hb-feature', 'data-keep': `${at}:${keep}`, open, 'data-opened': String(open) }, el('summary', {}, sum), el('div', { class: 'hb-body' }, ...inside));

  /* ---- the facts ---- */
  const save = (i) => {
    const s = pick([['', 'Choose one'], ...ABILITIES.filter((a) => a === o.savingThrows[i] || !o.savingThrows.includes(a)).map((a) => [a, ABILITY_NAMES[a]])], o.savingThrows[i], `saves:${i}`,
      (v) => { const next = [o.savingThrows[0] || '', o.savingThrows[1] || '']; next[i] = v; o.savingThrows = next; });
    s.setAttribute('aria-label', `Saving throw ${i + 1}`);
    return s;
  };
  const skillN = el('input', { type: 'number', min: '0', max: '18', value: String(o.skills.n), 'data-keep': `${at}:skills:n`,
    onInput: typed((e) => { o.skills.n = Math.min(18, Math.max(0, Math.round(Number(e.target.value)) || 0)); delete o._guess.skills; }), onChange: later });
  const facts = el('div', { class: 'hb-head' },
    field('Name', text(o, 'name', 'name', { class: 'hb-name', maxlength: '120' })),
    field('Edition', pick([['2014', '2014'], ['2024', '2024']], o.ruleset, 'ruleset', (v) => { o.ruleset = v; })),
    field('Hit die', pick([['', 'Choose one'], ...[6, 8, 10, 12].map((n) => [n, `d${n}`])], o.hitDie, 'hitDie', (v) => { o.hitDie = Number(v) || null; })),
    el('fieldset', { class: 'field is-wide rule-checks hb-picks' }, el('legend', {}, 'Two saving throws'), el('div', {}, save(0), save(1))),
    said('primaryAbility', field('Primary ability', text(o, 'primaryAbility', 'primaryAbility', {}, () => { delete o._guess.primaryAbility; }))),
    said('skills', field('How many skills', skillN)),
    ticks('Skills to choose from', Object.keys(SKILLS).map(title).map((s) => tick(s, o.skills.from.includes(s), `skill:${s}`,
      (on) => { o.skills.from = Object.keys(SKILLS).map(title).filter((x) => (x === s ? on : o.skills.from.includes(x))); }))),
    ticks('Armour training', ['Light', 'Medium', 'Heavy', 'Shields'].map((a) => tick(a, o.armour.includes(a), `armour:${a}`,
      (on) => { o.armour = ['Light', 'Medium', 'Heavy', 'Shields'].filter((x) => (x === a ? on : o.armour.includes(x))); }))),
    hint(field('Weapons', text(o, 'weaponProficiencies', 'weaponProficiencies')), 'Simple and Martial weapons'), field('Tools', text(o, 'toolProficiencies', 'toolProficiencies')),
    area('Starting equipment', 'startingEquipment', '3', 'Choose A or B: (A) ..., 8 GP; or (B) 50 GP'),
    said('subclassLevel', field('Its subclass is chosen at level', pick([[1, '1'], [2, '2'], [3, '3']], o.subclassLevel, 'subclassLevel', (v) => { o.subclassLevel = Number(v); delete o._guess.subclassLevel; }))),
    field('It looks like', pick([['', 'The house style'], ...classes.map((c) => [c.id, c.name])], o.basedOn, 'basedOn', (v) => { o.basedOn = v || null; })),
    said('feats', ticks('It gives a feat or higher scores at level', [...new Set([...FEATS_AT, ...o.feats])].sort((a, b) => a - b).map((l) => tick(String(l), o.feats.includes(l), `feat:${l}`,
      (on) => { o.feats = on ? [...o.feats, l].sort((a, b) => a - b) : o.feats.filter((x) => x !== l); delete o._guess.feats; }))
      .concat(tick('An epic boon at 19', o.boon, 'boon', (on) => { o.boon = on; delete o._guess.feats; })))));

  /* ---- numbers by level ---- */
  const used = (c) => [...o.pools.flatMap((p) => [p.max === c.uid && `how many ${p.name || 'there are'}`, p.most === c.uid && `the most ${p.name || ''} at once`, p.die === c.uid && `the die of ${p.name || 'a pool'}`]),
    ...o.lists.map((l) => l.count === c.uid && `how many of "${l.name}" it knows`), o.cast.how === 'points' && o.cast.most === c.uid && 'the most a spell may take'].filter(Boolean);
  const columns = box('Numbers by level', 'What grows with the level, beside the features: a number or a die. The sheet shows each one.', ...o.columns.map((c) => {
    const uses = used(c);
    return fold(`column:${c.uid}`, [el('strong', {}, c.name || 'No name yet'), ' ', el('span', { class: 'muted' }, stepWords(c))], Boolean(c._open),
      el('div', { class: 'hb-head' }, field('Name', text(c, 'name', `${c.uid}:name`, { maxlength: '60' })),
        field('It is', pick([['number', 'A number'], ['die', 'A die']], c.kind, `${c.uid}:kind`, (v) => { c.kind = v; }))),
      twenty(c.values, c.kind, c.uid, c.name || 'This column'),
      el('p', { class: 'muted' }, `${uses.length ? `Used for ${uses.join(', ')}.` : 'It is only shown.'}${c._read ? ' Read from the table on the page.' : ''}`),
      el('div', { class: 'btnrow' }, gone(o.columns, c, c.name || 'this column', () => letGo(o, c))));
  }), el('div', { class: 'btnrow' }, small('Add a number', () => { const c = newColumn({ _open: true }); o.columns.push(c); hooks.redrawAt(`${at}:${c.uid}:name`); })));

  /* ---- what it can spend ---- */
  const pools = box('What it can spend', null, ...o.pools.map((p) => {
    const plain = p.max === 'classlevel' || o.columns.some((c) => c.uid === p.max);
    const wrong = plain ? null : poolProblem(o, p);
    const amount = field('How many', pick([['classlevel', 'As many as its level'], ...numbers.slice(1), ['own', 'Something else']], plain ? p.max : 'own', `${p.uid}:max`, (v) => { p.max = v === 'own' ? '' : v; }));
    const own = plain ? null : field('Written out', text(p, 'max', `${p.uid}:formula`, wrong && p.max ? { 'aria-invalid': 'true' } : {}));
    if (own) hint(own, wrong && p.max ? wrong : '1 + int, or 2 * pb');
    return el('div', { class: 'hb-one' }, el('div', { class: 'hb-head' }, field('Name', text(p, 'name', `${p.uid}:name`, { maxlength: '60' })), amount, own,
      field('It comes back', pick(rests(p), p.recharge, `${p.uid}:recharge`, (v) => { p.recharge = v; })),
      field('The most at once', pick([['', 'No limit'], ...numbers.slice(1)], p.most, `${p.uid}:most`, (v) => { p.most = v; })),
      field('Each one is a die', pick([['', 'No'], ...dice], p.die, `${p.uid}:die`, (v) => { p.die = v; }))),
    el('div', { class: 'btnrow' }, gone(o.pools, p, p.name || 'this')));
  }), el('div', { class: 'btnrow' }, small('Add something to spend', () => { const p = newPool(); o.pools.push(p); hooks.redrawAt(`${at}:${p.uid}:name`); })));

  /* ---- what it chooses from ---- */
  const more = { columns: columnsOn(o), classPools: o.pools.map((p) => p.name.trim()).filter(Boolean) };
  const parts = { ...hooks, rules: (f, id) => hooks.rules(f, id, more) };
  const entryFields = (f) => [field('What it costs, in words', text(f, 'cost', `${f.id}:cost`, { maxlength: '80' })),
    field('It needs level', el('input', { type: 'number', min: '1', max: '20', value: f.needs ? String(f.needs) : '', 'data-keep': `${at}:${f.id}:needs`,
      onInput: typed((e) => { f.needs = Math.min(20, Math.max(0, Math.round(Number(e.target.value)) || 0)) || null; }) })),
    field('It needs anything else', text(f, 'prerequisite', `${f.id}:prerequisite`)),
    el('div', { class: 'field' }, tick('It may be taken more than once', f.repeatable, `${f.id}:repeatable`, (on) => { f.repeatable = on; }))];
  const lists = box('Lists to choose from', 'A hero of this class picks some of these in Build.', ...o.lists.map((l) => {
    const mine = o.features.map((f, i) => [f, i]).filter(([f]) => f._list === l.uid);
    return el('div', { class: 'hb-one' }, el('div', { class: 'hb-head' }, field('One of them is called', text(l, 'name', `${l.uid}:name`, { maxlength: '60' })),
      field('How many it knows', pick([['', 'Written out by level'], ...numbers.slice(1)], l.count, `${l.uid}:count`, (v) => { l.count = v; })),
      field('They may be changed', pick(CHANGES, l.changes, `${l.uid}:changes`, (v) => { l.changes = v; }))),
    l.count ? null : twenty(l.values, 'number', l.uid, `How many of ${l.name || 'these'}`),
    ...mine.map(([f, i], n) => partRow(o, f, i, 'thing to choose', parts, { shut: true, more: entryFields(f),
      lead: el('span', { class: 'muted' }, `${n + 1}.${f.needs ? ` From level ${f.needs}.` : ''}`) })),
    el('div', { class: 'btnrow' }, small(`Add ${l.name ? `a "${l.name}"` : 'one'}`, () => {
      const f = newEntry(l.uid, { _edit: true });
      o.features.push(f);
      hooks.redrawAt(`${placeOf(o, f)}:name`);
    }), small('Remove this list', () => { o.lists.splice(o.lists.indexOf(l), 1); o.features = o.features.filter((f) => f._list !== l.uid); draw(); }, { 'aria-label': `Remove the list ${l.name}` })));
  }), el('div', { class: 'btnrow' }, small('Add a list', () => { const l = newList(); o.lists.push(l); hooks.redrawAt(`${at}:${l.uid}:name`); })));

  /* ---- magic ---- */
  const c = o.cast;
  const mind = (first) => field('It casts with', pick([['', first], ...ABILITIES.map((a) => [a, ABILITY_NAMES[a]])], c.ability, 'cast:ability', (v) => { c.ability = v; }));
  const costs = c.cost && [1, 2, 3, 4, 5].map((n) => field(`A level ${n} spell costs`, el('input', { type: 'number', min: '0', max: '99', value: String(c.cost[n] ?? ''), 'data-keep': `${at}:cast:cost:${n}`,
    onInput: typed((e) => { c.cost = { ...c.cost, [n]: Math.max(0, Math.round(Number(e.target.value)) || 0) }; }) })));
  const levelsFrom = (from) => [['', 'It does not'], ...LEVELS.filter((l) => l >= from).map((l) => [l, `From level ${l}`])];
  const magic = box('Magic', null, el('div', { class: 'hb-head' }, said('cast', field('How it casts', pick(HOW, c.how, 'cast:how', (v) => { c.how = v; delete o._guess.cast; }))),
    c.how === 'as' ? hint(field('It casts as', pick([...(c.slots === null && c.as ? [] : [['', 'No class of the rules']]), ...classes.filter((x) => CASTS_AS.includes(x.id)).map((x) => [x.id, x.name])], c.as, 'cast:as', (v) => { c.as = v; delete o._guess.cast; })), 'Pact Magic, the Warlock\'s way, cannot be borrowed.') : null,
    c.how === 'as' ? field('Its spell slots are', pick([['', `Those of the ${classes.find((x) => x.id === c.as)?.name || 'class'}`], ['own', 'Its own']], c.slots === null ? '' : 'own', 'cast:own-slots', (v) => { c.slots = v ? borrowedSlots(c.as) : null; if (!v) c.as ||= 'wizard'; })) : null,
    c.how === 'as' ? mind(c.as ? `${ABILITY_NAMES[MIND[c.as]]}, as that class does` : 'Choose one') : null,
    ...(c.how === 'points' ? [field('It pays with', pick([['', 'Choose one'], ...o.pools.map((p) => [p.uid, p.name || 'No name yet'])], c.pool, 'cast:pool', (v) => { c.pool = v; })),
      field('A spell costs', pick([['', 'As many as its level'], ['own', 'Something else']], c.cost ? 'own' : '', 'cast:cost', (v) => { c.cost = v ? { 1: 1, 2: 2, 3: 3, 4: 4, 5: 5 } : null; })), ...(costs || []),
      field('The most a spell may take', pick([['', 'No limit'], ...numbers.slice(1)], c.most, 'cast:most', (v) => { c.most = v; })), mind('Choose one')] : []),
    pickStyle(o, pick)),
  c.how === 'as' && c.slots !== null ? hint(field('Its own spell slots', el('textarea', { rows: '6', 'data-keep': `${at}:cast:slots`, onInput: typed((e) => { c.slots = e.target.value; }), onChange: later }, c.slots), true),
    'A class level, then how many slots of spell level 1, 2, 3 and so on, as "3: 4, 2". A level that is left out has what the one before it has.') : null,
  area('Its own spell list', 'spells', '4', `One level to a line, as "Cantrips: Light" or "3: Fly, Haste".${c.how === 'as' && c.as ? ` Left empty, it is the ${classes.find((x) => x.id === c.as)?.name || 'class'}'s.` : ''}`),
  el('details', { class: 'hb-feature', 'data-keep': `${at}:great`, open: Object.values(o.great).some(Boolean) }, el('summary', {}, 'A high spell, cast once a long rest without a slot'),
    el('div', { class: 'hb-head' }, GREAT.map((n) => field(`One of level ${n}`, pick(levelsFrom(1), o.great[n] || '', `great:${n}`, (v) => { o.great[n] = v; }))))));

  /* ---- its features ---- */
  const levelField = (f) => field('Level', el('input', { type: 'number', min: '1', max: '20', value: String(f.level), 'data-keep': `${at}:${f.id}:level`,
    onInput: typed((e) => { f.level = Math.min(20, Math.max(1, Math.round(Number(e.target.value)) || 1)); f._guess = false; }) }));
  const counted = countedOn(o);
  const own = o.features.map((f, i) => [f, i]).filter(([f]) => !f._list).sort(([a], [b]) => a.level - b.level);
  const row = el('div', { class: 'btnrow' }, small('Add a feature', () => { const f = newFeature(o); o.features.push(f); hooks.redrawAt(`${placeOf(o, f)}:name`); }, { class: 'act ghost small hb-add' }));
  if (o._taken) row.append(small(`Put ${o._taken.f.name || 'it'} back`, () => { o.features.splice(o._taken.i, 0, o._taken.f); o._taken = null; draw(); }, { class: 'act ghost small hb-undo' }));
  const features = box('Features', null, ...own.map(([f, i]) => partRow(o, f, i, 'feature', parts, { shut: true, more: [levelField(f)], counted: counted(f),
    lead: el('span', { class: 'lvl ghost' }, `L${f.level}${f._guess ? ', a guess' : ''}`) })), row);

  const warns = classWarns(o, hooks.spells);
  const panel = el('div', { class: 'panel rivets hb-review hb-origin hb-class-review', 'data-brew': o._uid },
    el('h3', { tabindex: '-1' }, o.name || 'A new class'), el('p', { class: 'muted' }, `${cap('whole class')} \u00b7 ${o.ruleset}`),
    o._saved ? el('p', { class: 'muted' }, 'This is in your library. Saving changes it for every hero who has it.') : null,
    warns.length ? el('div', { class: 'hb-left', role: 'status' }, warns.map((w) => el('p', { class: 'is-warn' }, w))) : null,
    leftOut(o, at, draw), facts, features, columns, pools, lists, magic, area('About it, in words', 'about', '4'),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act', onClick: hooks.save }, 'Save'), el('button', { type: 'button', class: 'act ghost', onClick: hooks.discard }, o._saved ? 'Close' : 'Discard')));
  return panel;
}

/** A column that is taken away is let go by what was set to it here. A list keeps the numbers it had. */
function letGo(o, c) {
  for (const p of o.pools) for (const k of ['max', 'most', 'die']) if (p[k] === c.uid) p[k] = '';
  for (const l of o.lists) if (l.count === c.uid) Object.assign(l, { count: '', values: [...c.values] });
  if (o.cast.most === c.uid) o.cast.most = '';
}

/** What the page has and its level table does not name: most often a subclass's. Nothing is thrown away unasked. */
function leftOut(o, at, draw) {
  if (!o._left?.length) return null;
  return el('div', { class: 'hb-left' }, el('details', { 'data-keep': `${at}:left` },
    el('summary', {}, `${o._left.length} ${o._left.length === 1 ? 'part' : 'parts'} of the page not taken in: ${o._table ? `the level table does not name ${o._left.length === 1 ? 'it' : 'them'}` : 'it looks like the title over the subclasses'}`),
    el('p', {}, 'What belongs to a subclass comes in as a page of its own, once this class is saved. What belongs to the class is taken in here.'),
    o._left.map((f) => el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, `L${f.level} ${f.name}`),
      small('Take it in', () => { o._left = o._left.filter((x) => x !== f); o.features.push(benchedPart(o, f)); draw(); }, { 'aria-label': `Take in ${f.name}` })))));
}

const pickStyle = (o, pick) => field('A fighting style', pick([['', 'None'], ...LEVELS.map((l) => [l, `At level ${l}`])], o.style, 'style', (v) => { o.style = v; }));
