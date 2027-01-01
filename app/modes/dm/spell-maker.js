/**
 * World, "Spells": make a spell, change one, say what a missing one is called,
 * and carry many in and out as one file.
 *
 * The record and everything it means are core/spellwork.js; reading pasted
 * words is core/spellread.js; what is missing, other names and packs are
 * core/spellshelf.js; how strong it is, homebrew/spell-power.js. This is the
 * form, the card beside it, and the saving.
 * Each saving function gives { ok, say, kind }, as the drawer's do.
 */

import { el, inTurn, inWords, md, saveJson, toast } from '../../core/store.js';
import { changeRecord, compendiumWithCustom, dataFile, db, notSaved } from '../../core/db.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS } from '../../core/rules2024.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { loadMaterials, materialsFor } from '../../core/materials.js';
import {
  CASTERS, ENDS, ROLLS, SCHOOLS, SHAPES, blankForm, formOf, isWorkedOut, recordOf, sayCast, spellId, spellProblems,
} from '../../core/spellwork.js';
import { copyForm, readSpell, recordForm } from '../../core/spellread.js';
import { GROUPS, HOW_GOOD, spellPower, spellPowers } from '../../homebrew/spell-power.js';
import {
  KIND, isName, keyOf, leaveOut, lookAtPack, missingSpells, namesSpell, otherName, packFile, readPack, spellCalled, spellsNamedBy,
} from '../../core/spellshelf.js';
import { askSheet, field } from '../../ui/kit.js';

const good = (say) => ({ ok: true, say, kind: 'ok' });
const bad = (say, kind = 'bad') => ({ ok: false, say, kind });
const capital = (s) => String(s).replace(/^./, (c) => c.toUpperCase());
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

let read = null;       // { records, spells, homebrew, heroes, numbers, effects }, null before the first time
let form = blankForm();
let editing = null;    // { id, updatedAt } of the one that is being changed
let clean = JSON.stringify(form);   // the form as it was opened: what differs was typed since
let pasted = '';
let pack = null;       // { name, rows, others } while one is looked at
const run = inTurn();

export async function readSpells() {
  const [records, spells, homebrew, heroes, numbers, effects] = await Promise.all([db.list(KIND), compendiumWithCustom('spells'),
    db.list('homebrew').catch(() => []), db.list('characters').catch(() => []),
    dataFile('spell-mechanics.json').then((x) => x.mechanics).catch(() => null), dataFile('effects.json').then((x) => x.effects).catch(() => ({})), loadMaterials()]);
  read = { records, spells, homebrew, heroes, numbers, effects };
  if (wanted && !unsaved()) { const was = wanted; wanted = null; begin(was); }
}

let wanted = null;
let asking = false;
/** Opened from somewhere else: `from` is 'new', 'copy', 'change', or 'record' with the `record` a reader of PDFs made and what it is `missing`. */
export function startSpell(want) {
  if (want?.from) wanted = want;
}

/** Put this into the form. What stood there is gone, so mayLeave() is asked first. */
function start(next, change = null) {
  form = next;
  editing = change;
  clean = JSON.stringify(next);
}

/** Is there something in the form that is not kept? `but` is a field that does not count. */
const unsaved = (but) => { const was = JSON.parse(clean); return JSON.stringify(but ? { ...form, [but]: was[but] } : form) !== clean; };

/** The form holds one spell. Before another takes its place, one that is half made is asked about. */
async function mayLeave(but) {
  if (!unsaved(but)) return true;
  return Boolean(await askSheet(`${editing ? `The change to ${editing.name}` : form.name.trim() || 'The spell in the form'} is not kept yet`, (done) => [
    el('p', {}, 'The form holds one spell at a time. If you go on, what you typed is lost.'),
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Go on without it')], 'Stay with it'));
}

function begin({ id, name, from, record, missing }) {
  if (from === 'new') { start({ ...blankForm(), name: name || '' }); return; }
  if (from === 'record') {
    if (!record) return;
    // One of this name is kept already ("Keep all" of a book): it is that one that is changed, with what the reader took.
    const kept = read.records.find((r) => !isName(r) && keyOf(r.name) === keyOf(record.name));
    const next = recordForm(record, missing);
    start(kept ? { ...next, dmOnly: kept.dmOnly === true } : next, kept ? { id: kept.id, updatedAt: kept.updatedAt, name: kept.name } : null);
    return;
  }
  if (from === 'change') {
    const rec = read.records.find((r) => r.id === id && !isName(r));
    if (rec) start(formOf(rec), { id: rec.id, updatedAt: rec.updatedAt, name: rec.name });
    return;
  }
  const spell = read.spells.find((s) => (s.shadowed || s.id) === id) || spellCalled(name, read.spells);
  if (spell) copyOf(spell);
}

/** Start from a spell that is there. What the app knows of its numbers comes along, to be looked over. */
const copyOf = (spell) => start(copyForm(spell, { numbers: read.numbers, effects: read.effects, materials: spell.custom ? [] : materialsFor(spell) }));

/* ------------------------------------------------------------------ */
/* saving                                                              */
/* ------------------------------------------------------------------ */

const booksOf = () => read.spells.filter((s) => !s.custom);
/** The id heroes know a record by: one a book took is told by `shadowed`. */
const heldAs = (id) => read.spells.find((s) => s.shadowed === id)?.id || id;

/** What names it anywhere: the homebrew, and the DM's own items. */
async function namedIn(name) {
  const lists = await Promise.all([db.list('homebrew'), db.list('custom-items')]);
  return lists.flat().filter((b) => namesSpell(b, name)).map((b) => b.name || b.id);
}

/** Who has it: heroes who chose it, and what names it. */
async function whoHas(rec) {
  const [heroes, homebrew] = await Promise.all([db.list('characters'), db.list('homebrew')]);
  const id = heldAs(rec.id);
  const names = homebrew.filter((b) => spellsNamedBy(b).some((s) => keyOf(s.name) === keyOf(rec.name)));
  const chose = (h) => [...(h.spells?.known || []), ...(h.spells?.prepared || [])].includes(id)
    || (h.classes || []).some((c) => names.some((b) => b.id === c.subclass || b.id === c.class));
  return { heroes: heroes.filter(chose).map((h) => h.name || 'Unnamed'), names: names.map((b) => b.name || b.id) };
}

/** Everything that stops this form: what the record is wrong in, and what only the shelf knows. */
function stops(rec) {
  const out = spellProblems(rec);
  if (!rec.how) out.push({ at: 'how', say: 'Say how it works, or choose "Only words".' });
  if (rec.name && spellCalled(rec.name, booksOf())) out.unshift({ at: 'name', say: 'The books have a spell of this name. Give yours another.' });
  else if (rec.name && spellCalled(rec.name, read.spells.filter((s) => s.custom), editing?.id ?? null)) out.unshift({ at: 'name', say: 'You have a spell of this name already.' });
  return out;
}

export async function keepSpell(rec, was = null) {
  try {
    if (rec.dmOnly) {
      const { heroes } = await whoHas({ ...rec, id: was?.id || rec.id || '', name: was?.name || rec.name });
      if (heroes.length) return bad(`${inWords(heroes)} ${heroes.length > 1 ? 'have' : 'has'} this spell, so it cannot be kept from the players.`, 'warn');
    }
    if (!was) {
      const ids = new Set([...read.records, ...read.spells].map((r) => r.id));
      const own = spellId(rec.name);
      let id = own;
      for (let n = 2; ids.has(id); n += 1) id = `${own}-own${n > 2 ? n : ''}`;
      const { made } = await db.add(KIND, { ...rec, id });
      return made ? good(`${rec.name} is kept${await forgetName(rec.name)}`) : bad('Another spell was kept under that name just now. Look at the list, then try again.', 'warn');
    }
    let moved = false;
    let undo = null;
    const there = await db.get(KIND, was.id);
    if (!there) return bad('It is gone: somebody removed it. Choose "Keep it as a new one".', 'warn');
    // One that is kept back goes by the new name first and is saved after: a player's phone asks for the
    // homebrew at each save, and the server would no longer know that the old name in it is a secret.
    if (rec.dmOnly) undo = await callOld(was.name, rec.name, true);
    try {
      await changeRecord(KIND, there, (now) => {
        moved = Boolean(was.updatedAt && now.updatedAt && now.updatedAt !== was.updatedAt);
        return moved ? now : { ...rec, id: was.id };
      }, { read: () => db.get(KIND, was.id) });
    } catch (err) { await undo?.().catch(() => {}); throw err; }
    if (moved) await undo?.();
    if (moved) return bad('It was changed on another screen since you opened it. Nothing was written over. Open it again from the list.', 'warn');
    const more = keyOf(was.name) === keyOf(rec.name) ? '' : await forgetName(rec.name, was.name);
    await keepOldName(was.name, rec.name, rec.dmOnly);
    return good(`${rec.name} is changed${more}. Whoever has it casts the new one.`);
  } catch (err) { return bad(notSaved(err)); }
}

/** A spell has this name now, so it is no other spell's any more. What to say of it; nothing when it was none's, or `mine`, its own name until now. */
async function forgetName(name, mine = name) {
  let more = '';
  for (const r of await db.list(KIND)) {
    if (isName(r) && keyOf(r.name) === keyOf(name)) {
      await db.del(KIND, r.id); // eslint-disable-line no-await-in-loop
      if (![keyOf(name), keyOf(mine)].includes(keyOf(r.sameAs))) more = `, and is no longer another name for ${r.sameAs}`;
    }
  }
  return more;
}

/** What names it by the old name still finds it, by a record of that name. Gives what takes it back, or null when nothing names it so. */
async function callOld(old, name, hidden) {
  if (keyOf(old) === keyOf(name) || !(await namedIn(old)).length) return null;
  const id = `called-${spellId(old)}`;
  const had = await db.get(KIND, id);
  await db.put(KIND, { id, name: old, sameAs: name, ...(hidden ? { dmOnly: true } : {}), custom: true });
  return () => (had ? db.put(KIND, had) : db.del(KIND, id));
}

/** Its other names go with it: to the new name, and out of the players' sight. */
async function keepOldName(old, name, hidden) {
  const { dmOnly } = hidden ? { dmOnly: true } : {};
  for (const r of await db.list(KIND)) {
    // eslint-disable-next-line no-await-in-loop
    if (isName(r) && keyOf(r.sameAs) === keyOf(old) && (r.sameAs !== name || r.dmOnly !== dmOnly)) await changeRecord(KIND, r, ({ dmOnly: was, ...now }) => ({ ...now, sameAs: name, ...(hidden ? { dmOnly: true } : {}) }));
  }
  if (!hidden) await callOld(old, name, false);
}

export async function removeSpell(rec) {
  try { await db.del(KIND, rec.id); return good(`${rec.name} is removed`); } catch (err) { return bad(notSaved(err)); }
}

export async function showSpell(rec) {
  const show = (r) => changeRecord(KIND, r, ({ dmOnly, ...now }) => now, { read: async () => (await db.get(KIND, r.id)) || r });
  try {
    await show(rec);
    // What else it is called was kept back with it.
    for (const r of await db.list(KIND)) if (isName(r) && r.dmOnly && keyOf(r.sameAs) === keyOf(rec.name)) await show(r); // eslint-disable-line no-await-in-loop
    return good(`The players can read and choose ${rec.name} now`);
  } catch (err) { return bad(notSaved(err)); }
}

/** Say what a missing spell is called here. */
export async function callIt(name, target) {
  const { record, say } = otherName(name, target, read.spells);
  if (!record) return bad(say, 'warn');
  try { await db.put(KIND, record); return good(`${record.name} is ${record.sameAs} from now on`); } catch (err) { return bad(notSaved(err)); }
}

/** A missing spell that this table does without: nothing that names it waits for it any more. */
export async function leaveItOut(name) {
  const { record, say } = leaveOut(name, read.spells);
  if (!record) return bad(say, 'warn');
  try { await db.put(KIND, record); return good(`${record.name} is left out. No feature waits for it any more`); } catch (err) { return bad(notSaved(err)); }
}

/** Whether the players see a spell that is here is never changed by a file (lookAtPack() in core/spellshelf.js): it may have been shown or kept back since. */
function asSeen(record, now) {
  if (isName(record) || !now.name) return record;
  const { dmOnly, ...rest } = record;
  return now.dmOnly === true ? { ...rest, dmOnly: true } : rest;
}

/** Keep what was ticked of a pack. What is there already is never written over unasked. */
export async function keepPack(rows) {
  let done = 0;
  const late = [];
  const names = new Set(read.records.filter(isName).map((r) => keyOf(r.name)));
  try {
    for (const { record, state } of rows) {
      // eslint-disable-next-line no-await-in-loop
      if (state === 'new') { if ((await db.add(KIND, record)).made) done += 1; else late.push(record.name);
        // eslint-disable-next-line no-await-in-loop
        if (!isName(record) && names.has(keyOf(record.name))) await forgetName(record.name);
      } else {
        // eslint-disable-next-line no-await-in-loop
        await changeRecord(KIND, { id: record.id }, (now) => asSeen(record, now), { read: async () => (await db.get(KIND, record.id)) || { id: record.id } });
        done += 1;
      }
    }
  } catch (err) {
    return bad(`${done} of ${rows.length} kept. ${notSaved(err)} Open the file again: what is here already is not taken twice.`);
  }
  return late.length ? bad(`${plural(done, 'spell')} kept. ${inWords(late)} came in from somewhere else meanwhile and stayed as it is.`, 'warn') : good(`${plural(done, 'spell')} kept`);
}

/* ------------------------------------------------------------------ */
/* the form                                                            */
/* ------------------------------------------------------------------ */

/** What is only asked for when one of these is filled in. */
const MORE = new Set(['damage', 'damage2', 'heals', 'temp', 'area', 'cost']);
const DIE = ['1d4', '1d6', '1d8', '1d10', '1d12'];

function makerPanel(act, redraw) {
  const { spells } = read;
  const say = () => tell();
  const looked = (at) => { if (at && form.look.includes(at)) form.look = form.look.filter((x) => x !== at); };
  const text = (key, label, at, more = {}, of = form) => field(label, el('input', { type: 'text', value: of[key] ?? '', autocomplete: 'off', 'data-keep': `spell:${label}`, 'aria-label': label, ...more,
    onInput: (e) => {
      const had = Boolean(String(of[key] ?? '').trim());
      of[key] = e.target.value;
      e.target.defaultValue = e.target.value;
      looked(at);
      // The first letter in one of these brings up boxes that belong to it.
      if (MORE.has(key) && had !== Boolean(e.target.value.trim())) redraw(); else say();
    } }));
  const count = (key, label, at, more = {}, of = form) => text(key, label, at, { inputmode: 'numeric', ...more }, of);
  const area = (key, label, at, rows = 3) => field(label, el('textarea', { rows: String(rows), 'data-keep': `spell:${label}`, 'aria-label': label,
    onInput: (e) => { form[key] = e.target.value; e.target.defaultValue = e.target.value; looked(at); say(); } }, form[key] || ''));
  const pick = (key, label, at, options) => field(label, el('select', { 'data-keep': `spell:${label}`, 'aria-label': label,
    onChange: (e) => { form[key] = e.target.value; looked(at); redraw(); } }, options.map(([v, words]) => el('option', { value: v, selected: String(form[key]) === String(v) }, words))));
  const tick = (label, on, set, at) => el('label', { class: 'spell-tick' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `spell:tick:${label}`,
    onChange: (e) => { set(e.target.checked); looked(at); redraw(); } }), ` ${label}`);
  const flag = (key, label, at) => tick(label, form[key], (v) => { form[key] = v; }, at);
  const part = (at, title, ...inside) => el('fieldset', { class: 'spell-part', 'data-part': at }, el('legend', {}, title,
    form.look.includes(at) ? el('span', { class: 'chip warn' }, 'Look this over') : null), ...inside.flat().filter(Boolean));
  const row = (...inside) => el('div', { class: 'drawer-does' }, inside.filter(Boolean));
  const cantrip = String(form.level) === '0';

  const box = el('section', { class: 'panel rivets drawer-make spell-make', 'aria-label': 'Make a spell' },
    el('h3', { tabindex: '-1' }, editing ? `Change ${editing.name}` : 'Make a spell'));

  if (!editing) {
    const like = el('input', { type: 'text', list: 'spell-names', 'data-keep': 'spell:like', 'aria-label': 'Start from a spell', autocomplete: 'off', placeholder: 'Ray of Frost' });
    box.append(el('div', { class: 'drawer-roll' }, field('Start from a spell', like),
      el('button', { type: 'button', class: 'act ghost', 'data-keep': 'spell:copy', onClick: async () => {
        const spell = spellCalled(like.value, spells);
        if (!spell) { toast('No spell of that name is here', 'warn'); return; }
        if (!await mayLeave('name')) return;
        const { name } = form;
        copyOf(spell);
        form.name = name;
        like.value = '';
        redraw();
        toast(`${spell.name} is copied into the form. Give yours a name of its own.`, 'ok');
      } }, 'Copy it')),
    el('datalist', { id: 'spell-names' }, spells.map((s) => el('option', { value: s.name }))),
    el('details', { class: 'desk-fold', 'data-keep': 'spell:paste-fold' }, el('summary', {}, 'Paste its words, and let the app fill in what it can'),
      el('textarea', { rows: '6', 'aria-label': 'The words of the spell', 'data-keep': 'spell:paste', placeholder: 'The whole of it: its name, its level and school, casting time, range, components, duration, and what it does.',
        onInput: (e) => { pasted = e.target.value; e.target.defaultValue = pasted; } }, pasted),
      el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost', onClick: () => {
        if (!pasted.trim()) { toast('Paste the words of the spell first', 'warn'); return; }
        ({ form } = readSpell(pasted, form));
        pasted = '';
        redraw();
        toast('The form is filled in from the words. Look over every part that is marked.', 'ok');
      } }, 'Read the words'))));
  }

  box.append(
    part('name', 'What it is', text('name', 'Its name', 'name', { maxlength: '80' }), row(
      pick('level', 'Level', 'level', [['', 'Choose ...'], ['0', 'Cantrip'], ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => [String(n), `Level ${n}`])]),
      pick('school', 'School', 'school', [['', 'Choose ...'], ...SCHOOLS.map((s) => [s, s])]))),
    part('classes', 'Who can choose it', el('div', { class: 'spell-ticks' }, CASTERS.map((c) => tick(c, form.classes.includes(c),
      (on) => { form.classes = on ? [...form.classes, c] : form.classes.filter((x) => x !== c); }, 'classes'))),
    field('Classes of your own, with commas between', el('input', { type: 'text', 'data-keep': 'spell:own-classes', value: form.classes.filter((c) => !CASTERS.includes(c)).join(', '),
      onInput: (e) => { e.target.defaultValue = e.target.value; form.classes = [...form.classes.filter((c) => CASTERS.includes(c)), ...e.target.value.split(',').map((x) => x.trim()).filter(Boolean)]; looked('classes'); say(); } })),
    form.classes.length ? null : el('p', { class: 'fine' }, 'With no class ticked, every class can choose it.')),
    part('time', 'Casting it', row(pick('time', 'Casting time', 'time', [['action', 'An action'], ['bonus', 'A bonus action'], ['reaction', 'A reaction'], ['minutes', 'Some minutes'], ['hours', 'Some hours'], ['other', 'In your own words']]),
      form.time === 'reaction' ? text('trigger', 'It waits for this: when ...', 'time', { placeholder: 'a creature within 60 feet of you casts a spell' })
        : ['minutes', 'hours'].includes(form.time) ? count('timeN', `How many ${form.time}`, 'time') : form.time === 'other' ? text('timeWords', 'The casting time, in words', 'time') : null),
    flag('ritual', 'It can be cast as a Ritual', 'time')),
    part('range', 'How far', row(pick('range', 'Range', 'range', [['feet', 'Some feet'], ['self', 'The caster'], ['touch', 'Touch'], ['sight', 'As far as the caster sees'], ['unlimited', 'Any distance'], ['other', 'In your own words']]),
      form.range === 'feet' ? count('feet', 'How many feet', 'range') : form.range === 'other' ? text('rangeWords', 'The range, in words', 'range') : null)),
    part('components', 'What casting it asks for', el('div', { class: 'spell-ticks' }, flag('v', 'Words (V)', 'components'), flag('s', 'A gesture (S)', 'components'), flag('m', 'A material (M)', 'components')),
      form.m ? [text('material', 'The material', 'components', { placeholder: 'a diamond worth 300+ GP' }),
        row(count('cost', 'Its price in gold pieces, if the spell names one', 'components'),
          String(form.cost).trim() ? text('costName', 'What it is called in a pack', 'components', { placeholder: 'diamond' }) : null),
        String(form.cost).trim() ? flag('used', 'The spell uses it up', 'components') : null,
        // The boxes are for one thing with a price. A few spells ask for more, and those stay.
        form.otherParts.length ? el('div', { class: 'btnrow' }, el('span', {}, `It asks for this as well: ${inWords(form.otherParts.map((p) => `${p.names[0]} (${p.gp} GP${p.used ? ', used up' : ''})`))}.`),
          el('button', { type: 'button', class: 'act ghost', onClick: () => { form.otherParts = []; looked('components'); redraw(); } }, 'Leave that out')) : null] : null),
    part('duration', 'How long it lasts', row(pick('lasts', 'Duration', 'duration', [['now', 'Over at once'], ['rounds', 'Some rounds'], ['minutes', 'Some minutes'], ['hours', 'Some hours'], ['days', 'Some days'], ['dispelled', 'Until dispelled'], ['other', 'In your own words']]),
      ['rounds', 'minutes', 'hours', 'days'].includes(form.lasts) ? count('lastsN', `It lasts how many ${form.lasts}`, 'duration') : form.lasts === 'other' ? text('lastsWords', 'The duration, in words', 'duration') : null),
    flag('concentration', 'It needs Concentration', 'duration')),
    part('text', 'Its words', area('text', 'What the players read', 'text', 6), cantrip ? area('cantripUpgrade', 'How it grows, in words (you may leave this empty)', 'up', 2)
      : area('higherLevel', 'What a higher slot does, in words (you may leave this empty)', 'up', 2)),
    ...worksParts({ text, count, pick, flag, part, row, cantrip }));

  const card = el('div', { class: 'drawer-comes spell-card', 'data-comes': '' });
  const wrong = el('div', { class: 'spell-wrong', role: 'status' });
  const save = el('button', { type: 'button', class: 'act', 'data-put': '', onClick: () => {
    const rec = recordOf(form);
    act('keep', () => keepSpell(rec, editing), () => { start(blankForm()); });
  } }, editing ? 'Keep the change' : 'Keep the spell');
  const started = () => editing || form.name.trim() || form.text.trim() || form.way || form.school;

  function tell() {
    const rec = recordOf(form);
    const list = stops(rec);
    save.disabled = list.length > 0;
    card.replaceChildren(...(started() ? [...cardOf(rec, list), powerOf(rec, list)].filter(Boolean) : [el('p', { class: 'muted' }, 'Fill in the form. The spell stands here as the players will read it, with what a casting will do.')]));
    const called = read.records.find((r) => isName(r) && rec.name && keyOf(r.name) === keyOf(rec.name) && keyOf(r.sameAs) !== keyOf(editing?.name || rec.name));
    if (called && started()) card.append(el('p', {}, `${called.name} is another name for ${called.sameAs} now. Once you keep this spell, that is forgotten.`));
    wrong.replaceChildren(...(started() && list.length ? [el('p', { class: 'drawer-wrong' }, `${list.length === 1 ? 'One thing stops' : `${list.length} things stop`} it from being kept:`),
      el('ul', {}, [...new Set(list.map((p) => p.say))].map((s) => el('li', {}, s)))] : []));
  }

  box.append(flag('dmOnly', 'Keep it from the players until I show it to them'), card, wrong,
    form.look.length ? el('div', { class: 'spell-look' }, el('p', {}, 'The app filled in the marked parts by itself. Read them against the words of the spell.'),
      el('button', { type: 'button', class: 'act ghost', onClick: () => { form.look = []; redraw(); } }, 'I have looked them all over')) : '',
    el('div', { class: 'btnrow' }, save,
      editing ? el('button', { type: 'button', class: 'act ghost', onClick: () => { editing = null; form.name = ''; redraw(); } }, 'Keep it as a new one') : null,
      started() ? el('button', { type: 'button', class: 'act ghost', onClick: () => { start(blankForm()); redraw(); } }, editing ? 'Leave it as it was' : 'Start again') : null));
  tell();
  return box;
}

/** "How it works", and what is only asked for some ways of working. */
function worksParts({ text, count, pick, flag, part, row, cantrip }) {
  const types = [['', 'The caster chooses'], ...DAMAGE_TYPES.map((t) => [t, capital(t)])];
  const rolls = form.way && form.way !== 'words';
  const comes = form.lasts !== 'now' && Boolean(form.damage.trim() || (form.way === 'sure' && (form.heals.trim() || form.temp.trim())));
  const out = [part('how', 'How it works', row(pick('way', 'How it lands', 'how', [['', 'Choose ...'], ['attack', 'The caster rolls to hit'], ['save', 'They make a saving throw'], ['sure', 'It just works'], ['words', 'Only words: nothing is rolled']]),
    form.way === 'attack' ? pick('attack', 'The attack is', 'how', [['ranged', 'Ranged'], ['melee', 'Melee']]) : form.way === 'save' ? pick('save', 'Which save', 'how', ABILITIES.map((a) => [a, ABILITY_NAMES[a]])) : null),
  rolls ? [
    row(text('damage', 'Damage dice', 'how', { placeholder: '8d6' }), form.damage.trim() ? pick('type', 'Damage type', 'how', types) : null),
    form.damage.trim() ? row(text('damage2', 'A second kind of damage', 'how', { placeholder: 'none' }), form.damage2.trim() ? pick('type2', 'Its type', 'how', types) : null) : null,
    form.damage.trim() ? flag('addsMod', 'Add the spellcasting modifier to the damage', 'how') : null,
    form.way === 'save' && form.damage.trim() ? flag('half', 'Half damage on a made save', 'how') : null,
    form.way === 'sure' ? [row(text('heals', 'Healing', 'how', { placeholder: '2d8' }), text('temp', 'Temporary hit points', 'how', { placeholder: '1d4+4' })),
      form.heals.trim() ? flag('healsMod', 'Add the spellcasting modifier to the healing', 'how') : null,
      form.temp.trim() ? flag('tempMod', 'Add the spellcasting modifier to the temporary hit points', 'how') : null] : null,
    // Only the measure of its strength asks this, and only of what lasts. Left open, the words are read for it.
    comes ? pick('again', `Does the ${form.damage.trim() ? 'damage' : 'healing'} come again on later turns?`, 'how', [['', 'The app reads that from its words'], ['yes', 'Yes'], ['no', 'No']]) : null,
    row(count('area', 'An area, in feet', 'how', { placeholder: 'none' }), String(form.area).trim() ? pick('shape', 'Its shape', 'how', SHAPES.map((s) => [s, capital(s)])) : null),
    row(count('targets', 'How many creatures', 'how'), form.way !== 'save' && form.damage.trim() ? count('rays', 'How many rays or darts', 'how') : null)] : null,
  form.way ? text('summons', 'What it brings or summons, in words', 'how', { placeholder: 'nothing' }) : null,
  rolls ? el('p', { class: 'fine' }, 'The app does the numbers. What it cannot do by itself belongs in the words of the spell.') : null)];
  if (!rolls) return out;
  out.push(part('lays', 'What it leaves on somebody', row(pick('who', 'On whom', 'lays', [['', 'Nobody'], ['foe', 'A foe'], ['friend', 'Whoever the caster chooses'], ['self', 'The caster alone']]),
    form.who ? pick('ends', 'When it ends', 'lays', ENDS) : null),
  form.who ? [
    row(pick('condition', 'A condition', 'lays', [['', 'None'], ...CONDITIONS.filter((c) => c !== 'Exhaustion').map((c) => [c, c])]), pick('resist', 'Resistance to', 'lays', [['', 'Nothing'], ...DAMAGE_TYPES.map((t) => [t, capital(t)])])),
    row(count('ac', 'AC, more or less', 'lays', { placeholder: '0' }), count('hit', 'To hit, more or less', 'lays', { placeholder: '0' }), count('saves', 'Saves, more or less', 'lays', { placeholder: '0' }),
      count('checks', 'Checks, more or less', 'lays', { placeholder: '0' }), count('speed', 'Speed in feet, more or less', 'lays', { placeholder: '0' }), count('harm', 'Damage, more or less', 'lays', { placeholder: '0' }),
      count('hpMax', 'Maximum hit points more', 'lays', { placeholder: '0' })),
    row(pick('times', 'Speed', 'lays', [['', 'As it is'], ['2', 'Doubled'], ['0.5', 'Halved'], ['0', 'None']]), pick('die', 'A die', 'lays', [['', 'None'], ...DIE.map((d) => [d, d])]),
      form.die ? pick('dieOn', 'The die counts on', 'lays', ROLLS.map((r) => [r, r === 'D20 Tests' ? 'every d20 roll' : r])) : null,
      pick('lean', 'Advantage or disadvantage', 'lays', [['', 'Neither'], ['advantage', 'Advantage'], ['disadvantage', 'Disadvantage']]),
      form.lean ? pick('leanOn', 'It counts on', 'lays', ROLLS.map((r) => [r, r === 'D20 Tests' ? 'every d20 roll' : r])) : null),
    form.die ? flag('dieLess', 'The die is taken off, not added', 'lays') : null,
    text('says', 'What it says on their phone (you may leave this empty)', 'lays', { maxlength: '400' })] : null));
  if (cantrip) {
    out.push(part('up', 'What it does at higher levels', form.damage.trim() ? [row(...[5, 11, 17].map((at) => text(at, `Damage from level ${at}`, 'up', { placeholder: 'the same' }, form.grow))),
      form.way !== 'save' ? row(...[5, 11, 17].map((at) => count(at, `Rays from level ${at}`, 'up', { placeholder: 'the same' }, form.growRays))) : null]
      : el('p', { class: 'fine' }, 'A cantrip grows in its damage, and this one has none.')));
  } else {
    out.push(part('up', 'What each higher slot level adds', row(
      form.damage.trim() ? text('upDamage', 'More damage', 'up', { placeholder: '1d6' }) : null,
      form.damage.trim() && form.damage2.trim() ? text('upDamage2', 'More of the second kind', 'up', { placeholder: 'none' }) : null,
      form.way === 'sure' && form.heals.trim() ? text('upHeals', 'More healing', 'up', { placeholder: '2d8' }) : null,
      form.way === 'sure' && (form.heals.trim() || form.temp.trim()) ? count('upFlat', 'A plain number more', 'up', { placeholder: '5' }) : null,
      form.damage.trim() && form.way !== 'save' ? count('upRays', 'More rays or darts', 'up', { placeholder: '0' }) : null,
      count('upTargets', 'More creatures', 'up', { placeholder: '0' }))));
  }
  return out;
}

/** The spell as the players read it, and what a casting does. `list` is what is wrong with it still. */
function cardOf(rec, list) {
  const line = (label, value) => (value ? el('p', { class: 'spell-line' }, el('strong', {}, `${label}: `), value) : null);
  const level = rec.level === 0 ? 'Cantrip' : rec.level ? `Level ${rec.level}` : 'No level yet';
  const broken = list.some((p) => ['how', 'damage', 'healing', 'temp', 'area', 'targets', 'up', 'lays', 'level'].includes(p.at));
  return [el('p', {}, el('strong', {}, rec.name || 'No name yet')), el('p', { class: 'muted' }, `${[level, rec.school].filter(Boolean).join(' ')}${rec.classes.length ? ` (${rec.classes.join(', ')})` : ''}`),
    line('Casting time', rec.castingTime), line('Range', rec.range), line('Components', [rec.components, rec.material && `(${rec.material})`].filter(Boolean).join(' ')), line('Duration', rec.duration),
    el('div', { html: md(rec.text) }), line('With a higher slot', rec.higherLevel), line('At higher levels', rec.cantripUpgrade),
    el('p', { class: 'spell-does', 'data-does': '' }, el('strong', {}, 'What a casting does: '), broken ? 'This is said once the numbers below are right.' : sayCast(rec))].filter(Boolean);
}

/** The parts of the form the measure reads. While one of them is wrong, nothing is said of its strength. */
const MEASURED = ['how', 'damage', 'healing', 'temp', 'area', 'targets', 'up', 'lays', 'level', 'duration', 'time', 'range'];

/**
 * How strong it is, under the card: the level it plays like, what that is made
 * of, what is not in the number, and dice that would fit its level. Advice: it
 * stops nothing from being kept. Null while how it works is not said.
 */
function powerOf(rec, list) {
  if (!isWorkedOut(rec) || list.some((p) => MEASURED.includes(p.at))) return null;
  const power = spellPower(rec);
  const { note } = spellPowers([rec]);
  const lines = [...power.parts.map((p) => p.say), ...power.cannot.map((c) => c.say), power.change?.say, power.up?.say].filter(Boolean);
  return el('div', { class: 'spell-power', 'data-power': power.verdict },
    el('p', {}, el('strong', {}, 'How strong it is: '), power.say),
    lines.length ? el('ul', {}, lines.map((s) => el('li', {}, s))) : null,
    note ? el('p', { class: 'spell-power-note' }, el('span', { class: 'chip warn' }, 'Look first'), ` ${note}`) : null,
    power.judged ? el('details', { class: 'desk-fold', 'data-keep': 'spell:power-how' }, el('summary', {}, 'How good this measure is'),
      el('p', { class: 'fine' }, `It is advice, and never a reason not to keep a spell. ${HOW_GOOD}`)) : null);
}

/* ------------------------------------------------------------------ */
/* the rest of the tab                                                 */
/* ------------------------------------------------------------------ */

const toMaker = (redraw) => {
  redraw();
  const at = document.querySelector('.spell-make h3');
  at?.focus({ preventScroll: true });
  at?.scrollIntoView({ block: 'start' });
};
const button = (words, about, onClick, more = {}) => el('button', { type: 'button', class: 'act ghost', 'aria-label': `${words}: ${about}`, 'data-keep': `spells:${about}:${words}`, ...more, onClick }, words);

function missingPanel(act, redraw) {
  const list = missingSpells(read.homebrew, read.spells, read.records);
  const box = el('section', { class: 'panel rivets', 'aria-label': 'Missing spells' }, el('h3', {}, `Missing spells (${list.length})`));
  if (!list.length) {
    const out = read.records.filter((r) => isName(r) && r.leftOut).length;
    box.append(el('p', { class: 'empty' }, out ? `No spell is missing. ${out} ${out === 1 ? 'is' : 'are'} left out, see below.` : 'Every spell that your homebrew names is here.'));
    return box;
  }
  const names = (by) => { const said = by.slice(0, 3).map((b) => b.name); return by.length > 3 ? `${said.join(', ')} and ${by.length - 3} more` : inWords(said); };
  box.append(el('p', { class: 'muted' }, 'Your homebrew names these, and no book here has them. A hero who should have one cannot cast it yet. One that you leave out is gone from their sheets, and you can ask for it again below.'),
    el('ul', { class: 'drawer-list' }, list.map((m) => el('li', { class: 'drawer-thing', 'data-missing': m.name }, el('h4', {}, m.name), el('p', { class: 'muted' }, `Named by ${names(m.by)}.`),
      el('div', { class: 'btnrow' }, button('Make it', m.name, async () => { if (await mayLeave()) { start({ ...blankForm(), name: m.name }); toMaker(redraw); } }),
        button('It is called ...', m.name, async () => {
          const target = await askSheet(`${m.name} is called ...`, (done) => {
            const box_ = el('input', { type: 'text', list: 'spell-names-too', autocomplete: 'off', 'aria-label': 'The spell it is' });
            return [el('p', { class: 'muted' }, 'The books may have it under another name. Everything that names it then gets that spell.'), field('The spell it is', box_),
              el('datalist', { id: 'spell-names-too' }, read.spells.map((s) => el('option', { value: s.name }))),
              el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(box_.value) }, 'That is the one')];
          });
          if (target) act(`call:${m.name}`, () => callIt(m.name, target));
        }), button('Leave it out', m.name, () => act(`call:${m.name}`, () => leaveItOut(m.name))))))));
  return box;
}

/** All of your own against the spells of the book, the furthest off first. The book's are the measure, and are never in this list. */
function besideTheBook(own, redraw) {
  const { rows, groups, say, note } = spellPowers(own);
  if (!rows.length) return null;
  const off = groups.over.length + groups.under.length;
  return el('details', { class: 'desk-fold spell-beside', 'data-keep': 'spells:beside' },
    el('summary', {}, `All of them beside the book's${off ? ` (${off} off their level)` : ''}`),
    el('p', {}, say), note ? el('p', { class: 'spell-power-note' }, el('span', { class: 'chip warn' }, 'Look first'), ` ${note}`) : null,
    ...GROUPS.filter(([key]) => groups[key].length).map(([key, title]) => el('div', { 'data-group': key }, el('h4', {}, `${title} (${groups[key].length})`),
      el('ul', { class: 'drawer-list' }, groups[key].map(({ spell, power }) => el('li', { class: 'drawer-thing' }, el('p', {}, el('strong', {}, spell.name || spell.id), `: ${power.say}`),
        power.change?.say ? el('p', { class: 'muted' }, power.change.say) : null,
        key === 'over' || key === 'under' ? el('div', { class: 'btnrow' }, button('Look at it', spell.name || spell.id, async () => { if (await mayLeave()) { begin({ id: spell.id, from: 'change' }); toMaker(redraw); } })) : null))))),
    el('p', { class: 'fine' }, `The book's spells are the measure and stay as they are printed. ${HOW_GOOD}`));
}

/** A name is a secret only as long as a spell kept back has it. */
const comesOut = (where) => `The players do not know this name. Once it is gone, they can read it in ${inWords(where)}. Take it out there first if it is to stay a secret.`;

function ownPanel(act, redraw) {
  const own = read.records.filter((r) => !isName(r)).sort((a, b) => String(a.name || a.id).localeCompare(String(b.name || b.id)));
  const names = read.records.filter((r) => isName(r) && !r.leftOut);
  const gone = read.records.filter((r) => isName(r) && r.leftOut);
  const box = el('section', { class: 'panel rivets', 'aria-label': 'Your spells' }, el('h3', {}, `Your spells (${own.length})`));
  const beside = besideTheBook(own, redraw);
  if (beside) box.append(beside);
  if (!own.length) box.append(el('p', { class: 'empty' }, 'You have made none yet. A spell you keep is in every list where the book\'s are.'));
  box.append(el('ul', { class: 'drawer-list' }, own.map((r) => (r._error ? el('li', { class: 'drawer-thing' }, el('h4', {}, 'A spell that cannot be read'), el('p', {}, `Its file (${r.id}) is damaged. A daily copy can be put back in Settings.`))
    : el('li', { class: 'drawer-thing', 'data-spell': r.id }, el('h4', {}, r.name || r.id),
      el('p', { class: 'muted' }, `${r.level === 0 ? 'Cantrip' : `Level ${r.level ?? '?'}`}${r.school ? `, ${r.school}` : ''}.${r.dmOnly ? ' The players do not see it.' : ''}`),
      el('p', {}, isWorkedOut(r) ? sayCast(r) : 'The app does not know how it works yet, so it is cast as its words. Press "Change" to say.'),
      r.look?.length ? el('p', {}, el('span', { class: 'chip warn' }, 'To be looked over')) : null,
      el('div', { class: 'btnrow' }, button('Change', r.name, async () => { if (await mayLeave()) { begin({ id: r.id, from: 'change' }); toMaker(redraw); } }),
        button('Copy', r.name, async () => { if (await mayLeave()) { copyOf(read.spells.find((s) => (s.shadowed || s.id) === r.id && s.custom) || { ...r, custom: true }); toMaker(redraw); } }),
        r.dmOnly ? button('Show it to the players', r.name, () => act(r.id, () => showSpell(r))) : null,
        button('Remove', r.name, async () => {
          let who;
          let where;
          try { [who, where] = await Promise.all([whoHas(r), r.dmOnly ? namedIn(r.name) : []]); } catch (err) { toast(notSaved(err), 'bad'); return; }
          const yes = await askSheet(`Remove ${r.name}?`, (done) => [
            who.heroes.length ? el('p', {}, `${inWords(who.heroes)} ${who.heroes.length > 1 ? 'have' : 'has'} it. They keep its name and cannot cast it any more.`) : null,
            who.names.length ? el('p', {}, `${inWords(who.names)} ${who.names.length > 1 ? 'name' : 'names'} it. It is then listed as missing.`) : null,
            where.length ? el('p', {}, comesOut(where)) : null,
            el('p', {}, 'It cannot be got back, but out of a daily copy in Settings.'),
            el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Remove it')].filter(Boolean), 'Leave it');
          if (yes) act(r.id, () => removeSpell(r), () => { if (editing?.id === r.id) start(blankForm()); });
        })))))));
  if (names.length) {
    box.append(el('h4', {}, 'Other names'), el('ul', { class: 'drawer-list' }, names.map((n) => el('li', { class: 'drawer-thing' }, el('p', {}, el('strong', {}, n.name), ` is ${n.sameAs}.`),
      el('div', { class: 'btnrow' }, button('Forget this name', n.name, async () => {
        let where;
        try { where = n.dmOnly ? await namedIn(n.name) : []; } catch (err) { toast(notSaved(err), 'bad'); return; }
        const yes = !where.length || await askSheet(`Forget the name ${n.name}?`, (done) => [el('p', {}, comesOut(where)),
          el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Forget it')], 'Leave it');
        if (yes) act(n.id, () => removeSpell(n));
      }))))));
  }
  if (gone.length) {
    box.append(el('h4', {}, 'Left out for good'), el('ul', { class: 'drawer-list' }, gone.map((n) => el('li', { class: 'drawer-thing' }, el('p', {}, el('strong', {}, n.name)),
      el('div', { class: 'btnrow' }, button('Ask for it again', n.name, () => act(n.id, async () => { const out = await removeSpell(n); return out.ok ? good(`${n.name} is asked for again`) : out; })))))));
  }
  return box;
}

const STATES = [['new', 'New here'], ['differs', 'You have these already, and yours are different'], ['no', 'Not taken']];

function packPanel(act, redraw) {
  const box = el('section', { class: 'panel rivets', 'aria-label': 'A pack of spells' }, el('h3', {}, 'A pack of spells'),
    el('p', { class: 'muted' }, 'All your spells in one file, to keep or to give to another DM, and the same way in. You see what is in a file before anything is kept.'));
  const file = el('input', { type: 'file', accept: '.json,application/json', hidden: true, 'aria-label': 'A file of spells', onChange: async () => {
    const [f] = file.files;
    file.value = '';
    if (!f) return;
    const got = readPack(await f.text());
    if (got.error) { toast(got.error, 'bad'); return; }
    pack = { name: f.name, others: got.others, rows: lookAtPack(got.rows, { books: booksOf(), own: read.records }).map((r) => ({ ...r, take: r.state === 'new' })) };
    redraw();
    document.querySelector('.spell-pack')?.scrollIntoView({ block: 'nearest' });
  } });
  const mine = read.records.filter((r) => !r._error);
  box.append(file, el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost', onClick: () => file.click() }, 'Open a file of spells'),
    el('button', { type: 'button', class: 'act ghost', disabled: !mine.length, onClick: () => { saveJson('toon-anvil-spells.json', packFile(mine)); toast(`${plural(mine.length, 'record')} in the file`, 'ok'); } }, 'Save mine to a file')));
  if (!pack) return box;
  const chosen = () => pack.rows.filter((r) => r.take);
  const take = el('button', { type: 'button', class: 'act', 'data-take': '', onClick: () => act('pack', () => keepPack(chosen()), () => { pack = null; }) });
  const count = () => { const n = chosen().length; take.textContent = n ? `Keep ${plural(n, 'spell')}` : 'Keep none'; take.disabled = !n; };
  const same = pack.rows.filter((r) => r.state === 'same').length;
  box.append(el('div', { class: 'spell-pack' }, el('h4', {}, `In ${pack.name}`), pack.others ? el('p', { class: 'muted' }, 'There is more in this file than spells. Only its spells are looked at here.') : null,
    same ? el('p', {}, `${plural(same, 'spell')} in it you have already, the very same.`) : null,
    STATES.map(([state, words]) => {
      const rows = pack.rows.filter((r) => r.state === state);
      if (!rows.length) return null;
      return el('details', { 'data-keep': `spells:pack:${state}`, open: true, 'data-opened': 'true' }, el('summary', {}, `${words} (${rows.length})`), el('ul', { class: 'drawer-list' }, rows.map((r) => el('li', { class: 'drawer-thing' },
        state === 'no' ? el('p', {}, el('strong', {}, r.record.name), `: ${r.say}`)
          : el('label', { class: 'spell-tick' }, el('input', { type: 'checkbox', checked: r.take, onChange: (e) => { r.take = e.target.checked; count(); } }), ` ${state === 'differs' ? 'Write over yours: ' : ''}${r.record.name}`),
        state === 'no' ? null : el('p', { class: 'muted' }, r.record.sameAs ? r.say : isWorkedOut(r.record) ? sayCast(r.record) : 'Only its words: how it works is not said.'),
        r.note ? el('p', {}, r.note) : null,
        r.record.look?.length ? el('p', {}, el('span', { class: 'chip warn' }, 'To be looked over')) : null))));
    }), el('div', { class: 'btnrow' }, take, el('button', { type: 'button', class: 'act ghost', onClick: () => { pack = null; redraw(); } }, 'Leave it'))));
  count();
  return box;
}

/** The whole tab. `redraw` paints the World screen again and keeps what is being typed. */
export function spellsPanel(redraw) {
  const page = el('div', { class: 'drawer spells' });
  if (!read) {
    page.append(el('p', { class: 'empty' }, 'Reading your spells ...'));
    return page;
  }
  const act = (what, work, done = () => {}) => {
    const mine = run(work, what);
    if (!mine) { toast('That is still being saved', 'warn'); return; }
    mine.catch((err) => bad(notSaved(err))).then(async (out) => {
      toast(out.say, out.kind);
      if (out.ok) done();
      await readSpells().catch(() => {});
      redraw();
    });
  };
  // Opened for a spell from somewhere else, while another one is half made.
  if (wanted && !asking) {
    asking = true;
    mayLeave().then((yes) => {
      asking = false;
      const was = wanted;
      wanted = null;
      if (yes && was) { begin(was); toMaker(redraw); }
    });
  }
  page.append(makerPanel(act, redraw), missingPanel(act, redraw), ownPanel(act, redraw), packPanel(act, redraw));
  return page;
}
