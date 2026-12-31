/**
 * A character out of a PDF: the player sends it and fills in what could not be
 * read, the DM sees them fitted to the rules and answers, and the player gets
 * the approved sheet back with the DM's notes.
 *
 * Nothing here decides a rule. core/sheetread.js makes the hero, fitrules.js
 * brings them inside the rules, and only the server makes them one of the
 * table's, when the DM says yes.
 */

import { authHeaders, compendiumWithCustom, db, serverBase } from '../core/db.js';
import { cap, classNamed, el, getState, inWords, listsHere, saveFile, setState, sign, sources, toast } from '../core/store.js';
import { derive } from '../core/derive.js';
import { ABILITIES, ABILITY_NAMES, SKILLS, subclassAt } from '../core/rules2024.js';
import { answer, openQuestions, pickBackground, pickSpecies } from '../core/levelup.js';
import { answerFrom, compare, heroFrom, raised, readSheet, withSkills } from '../core/sheetread.js';
import { fitToPoints, fitToRules } from '../core/fitrules.js';
import { handin, handins, NOTE_PARTS, pdfOf, readHandins, sendPdf } from '../core/handins.js';
import { newHeroId } from '../core/transfer.js';
import { carry } from '../modes/shop/stock.js';
import { forge, madeOn } from '../modes/shop/magic.js';
import { offer, drop } from './cards.js';
import * as session from '../core/session.js';
import * as live from '../core/live.js';
import { INSTALL_PAGE } from './scan-steps.js';

let work = null;            // what the player looks over: { id, file, read, hero, asked, scores, base, say, told }
let busy = false;
let reading = '';
let trouble = '';
let pictures = null;        // an answer whose pages are pictures nobody could read: { out }
const desk = new Map();     // the DM's answer to each while it is written: id -> { sentAt, notes, asIs, points, hp, out }

const solo = () => !session.isOpen();
const press = async (fn) => { if (busy) return; busy = true; try { await fn(); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; } };
const btn = (words, onClick, look = '', more = {}) => el('button', { type: 'button', class: `act ${look}`.trim(), onClick, ...more }, words);
const labelled = (label, node, key) => { node.setAttribute('aria-label', label); if (key) node.dataset.keep = key; return el('label', { class: 'field' }, label, node); };
/** A list to choose from. What the pages hint at stands first in it. */
const choose = (label, value, all, onPick, none = 'Not chosen', hints = []) => { const rows = hints.length ? [...all].sort((a, b) => rank(hints, a[0]) - rank(hints, b[0])) : all; return labelled(label, el('select', { onChange: (e) => onPick(e.target.value) },
  el('option', { value: '', selected: !value }, none), rows.map(([v, words]) => el('option', { value: v, selected: v === value }, words))), `handin:${label}`); };
const rank = (hints, id) => { const at = hints.indexOf(id); return at < 0 ? hints.length : at; };

let pool = null;           // the spells, the table's own among them: only some screens have them when they open
async function withPool() {
  if (pool) return;
  await (await import('../app.js')).withSpells();
  pool = await compendiumWithCustom('spells');
}
function ruleLists() {
  const { compendium, homebrew } = getState();
  return { ...listsHere(), spells: pool || compendium.spells || [], homebrew: homebrew || [] };
}
async function allLists() {
  await withPool();
  const items = await compendiumWithCustom('magic-items').catch(() => []);
  const eq = getState().compendium.equipment || {};
  return { ...ruleLists(), items: [...(eq.weapons || []), ...(eq.armor || []), ...(eq.gear || []), ...items] };
}
/** A thing of the sheet as it goes into a pack: a magic weapon or armour with the dice or the class of what it is made on. */
export function thing({ item, magic }) {
  const eq = getState().compendium.equipment || {};
  const made = madeOn(magic || item, eq);
  if (!made || (!magic && !item.rarity)) return carry(item);
  return forge(magic || item, magic ? item : made.bases[0], made);
}
const derived = (hero) => { try { return derive(hero, sources()); } catch { return null; } };
const classLine = (h) => (h.classes || []).map((c) => {
  const sub = c.subclass && (listsHere().classes.find((x) => x.id === c.class)?.subclasses || []).concat(getState().homebrew || []).find((s) => s.id === c.subclass);
  return `${classNamed(c.class)} ${c.level}${sub ? ` (${sub.name})` : ''}`;
}).join(' / ');
const nameIn = (list, id) => list.find((x) => x.id === id)?.name || '';

/* ------------------------------------------------------------------ */
/* the player                                                          */
/* ------------------------------------------------------------------ */

async function take(file, redraw) {
  if (!file) return;
  trouble = '';
  pictures = null;
  reading = file.name;
  redraw();
  const out = await sendPdf(file);
  reading = '';
  if (out.error || !out.id) {
    trouble = [out.error || 'That PDF could not be read.', ...(out.fix || [])].join(' ');
    redraw();
    return;
  }
  if (out.pictures && out.pictures !== 'read') { pictures = { out }; redraw(); return; }
  await use(out, redraw);
}

async function use(out, redraw) {
  try {
    const lists = await allLists();
    const read = readSheet(out, lists);
    const { hero, hidden } = heroFrom(read, sources(), lists, thing);
    const d = derived(hero);
    // Asked are the things the sheet did not say, as they were at first: an answer does not take its question away.
    work = { id: out.id, file: out.file, pictures: out.pictures === 'read', read, hero, scores: read.scores, base: null, say: '', told: [], lost: new Set(read.missing), hidden,
      asked: new Set((d?.choices || []).filter((c) => !c.value).map((c) => c.key)) };
  } catch (err) { trouble = `That sheet could not be made into a hero: ${err.message}`; }
  redraw();
  document.querySelector('.handin h3')?.scrollIntoView({ block: 'start' });
}

/** Change the hero, and keep the scores as the sheet has them. */
function change(fn, redraw, { skills = false } = {}) {
  let next = fn(structuredClone(work.hero));
  if (skills) {
    next = answerFrom(next, work.read, sources()).hero;
    next = withSkills(next, work.read, sources());
  }
  work.hero = raised(next, work.scores, sources());
  for (const c of derived(work.hero)?.choices || []) if (!c.value) work.asked.add(c.key);
  redraw();
}

/* What the pages only hint at: nothing of it is filled in before the player says so. */
const hinted = (key) => { const v = work.read.likely?.[key]; return Array.isArray(v) ? v : v ? [v] : []; };
const ids = (key) => hinted(key).map((h) => h.value);
/** A field with the words of the pages under it, and what they hint at to press. `rows` is [[words, press]], one for each hint. */
function says(field, key, rows) {
  const hints = hinted(key);
  if (!hints.length) return field;
  const quotes = [...new Set(hints.map((h) => h.quote).filter(Boolean))].slice(0, 2);
  return el('div', { class: 'handin-ask' }, field, el('div', { class: 'handin-says' },
    quotes.length ? el('p', { class: 'fine' }, 'Your pages say: ', quotes.flatMap((q, i) => [i ? ' And: ' : null, el('q', {}, q)])) : null,
    el('div', { class: 'btnrow' }, rows.map(([words, press_]) => btn(words, press_, 'ghost small')))));
}
const NUMBERS = [['hp', 'Hit points'], ['ac', 'Armor Class'], ['speed', 'Speed'], ['initiative', 'Initiative'], ['prof', 'Proficiency'], ['dc', 'Spell DC']];
const scoreWords = (scores) => ABILITIES.filter((a) => scores[a] !== undefined).map((a) => `${a.toUpperCase()} ${scores[a]}`).join(', ');

/** Of what was hinted at, what the player said yes to: [{ part, name, quote }], for the DM. */
function agreed() {
  const { hero, scores, read } = work;
  const { species, backgrounds } = listsHere();
  const now = { Name: hero.name, Class: classLine(hero), Level: classLine(hero), Species: nameIn(species, hero.species), Background: nameIn(backgrounds, hero.background), 'Ability scores': scoreWords(scores), Skills: read.skills.map(cap).join(', ') };
  const out = [];
  const add = (part, key, fits) => { const h = work.lost.has(key) || key === 'class' || key === 'skills' ? fits() : null; if (h?.quote) out.push({ part, name: now[part], quote: h.quote }); };
  add('Name', 'name', () => hinted('name').find((h) => h.value === hero.name));
  add('Class', 'class', () => hinted('classes').find((h) => h.value === hero.classes[0].class && !work.lost.has('class')));
  add('Level', 'level', () => hinted('level').find((h) => Number(h.value) === hero.classes[0].level));
  add('Species', 'species', () => hinted('species').find((h) => h.value === hero.species));
  add('Background', 'background', () => hinted('background').find((h) => h.value === hero.background));
  add('Ability scores', 'scores', () => hinted('scores').find((h) => Object.entries(h.value).every(([a, n]) => scores[a] === n)));
  for (const [k, part] of NUMBERS) { const h = hinted(k).find((x) => x.value === read.said[k]); if (h?.quote) out.push({ part, name: String(h.value), quote: h.quote }); }
  add('Skills', 'skills', () => hinted('skills').find((h) => h.value.some((s) => read.skills.includes(s))));
  // One that came back keeps what was agreed before, as far as it still stands.
  return [...out, ...work.told.filter((t) => now[t.part] === t.name && !out.some((o) => o.part === t.part))];
}

/** `only` gives the subclass of that class alone. */
function classFields(redraw, only = null) {
  const { classes } = listsHere();
  return work.hero.classes.flatMap((entry, i) => {
    const cls = classes.find((c) => c.id === entry.class);
    const subs = [...(cls?.subclasses || []), ...(getState().homebrew || []).filter((h) => h.kind === 'subclass' && h.class === entry.class)];
    const n = work.hero.classes.length > 1 ? ` ${i + 1}` : '';
    const at = subclassAt(cls);
    return [
      only !== null ? null : says(choose(`Class${n}`, work.lost.has('class') ? '' : entry.class, classes.map((c) => [c.id, c.name]), (v) => { if (v) { work.lost.delete('class'); work.asked.add('class'); change((h) => { h.classes[i] = { ...h.classes[i], class: v, subclass: null }; return h; }, redraw, { skills: true }); } }, 'Not chosen', ids('classes')),
      'classes', hinted('classes').map((h) => [`${classNamed(h.value)}${h.level ? ` ${h.level}` : ''}`, () => { work.lost.delete('class'); work.asked.add('class'); change((x) => { x.classes = [{ class: h.value, level: h.level || x.classes[0].level, subclass: (h.level || 0) >= 3 ? h.subclass || null : null }]; return x; }, redraw, { skills: true }); }])),
      only !== null ? null : says(choose(`Level${n}`, String(entry.level), Array.from({ length: 20 }, (_, x) => [String(x + 1), String(x + 1)]), (v) => { if (v) change((h) => { h.classes[i].level = Number(v); return h; }, redraw, { skills: true }); }),
      'level', hinted('level').map((h) => [`Level ${h.value}`, () => change((x) => { x.classes[i].level = Number(h.value); return x; }, redraw, { skills: true })])),
      entry.level >= at && subs.length && (only === null || only === i) ? choose(`Subclass${n}`, entry.subclass, subs.map((s) => [s.id, s.name]), (v) => change((h) => { h.classes[i].subclass = v || null; return h; }, redraw)) : null,
    ].filter(Boolean);
  });
}

const nameField = (redraw) => says(labelled('Name', el('input', { type: 'text', value: /^new character$/i.test(work.hero.name) ? '' : work.hero.name, maxlength: '120', onChange: (e) => { work.hero.name = e.target.value.trim(); redraw(); } }), 'handin:name'), 'name', hinted('name').map((h) => [h.value, () => { work.hero.name = h.value; redraw(); }]));
const speciesField = (redraw) => { const pick = (v) => change((h) => pickSpecies(h, v || null, derived(h)), redraw, { skills: true }); return says(choose('Species', work.hero.species, listsHere().species.map((s) => [s.id, s.name]), pick, 'Not chosen', ids('species')), 'species', ids('species').map((v) => [nameIn(listsHere().species, v), () => pick(v)])); };
const backgroundField = (redraw) => { const pick = (v) => change((h) => pickBackground(h, v || null, listsHere()), redraw, { skills: true }); return says(choose('Background', work.hero.background, listsHere().backgrounds.map((b) => [b.id, b.name]), pick, 'Not chosen', ids('background')), 'background', ids('background').map((v) => [nameIn(listsHere().backgrounds, v), () => pick(v)])); };
const scoreFields = (redraw) => says(el('div', { class: 'handin-scores' }, ABILITIES.map((a) => labelled(ABILITY_NAMES[a], el('input', { type: 'number', inputmode: 'numeric', min: '1', max: '30', value: work.scores[a] ?? '',
  onChange: (e) => { const n = parseInt(e.target.value, 10); if (n >= 1 && n <= 30) { work.scores = { ...work.scores, [a]: n }; change((h) => h, redraw); } } }), `handin:${a}`))),
  'scores', hinted('scores').map((h) => [scoreWords(h.value), () => { work.scores = { ...work.scores, ...h.value }; change((x) => x, redraw); }]));
const skillFields = (redraw) => says(el('fieldset', { class: 'handin-skills' }, el('legend', {}, 'Skills they are good at'), Object.keys(SKILLS).map((s) => el('label', {}, el('input', { type: 'checkbox', checked: work.read.skills.includes(s), 'data-keep': `handin:skill:${s}`,
  onChange: (e) => { work.read.skills = e.target.checked ? [...work.read.skills, s] : work.read.skills.filter((x) => x !== s); change((h) => h, redraw, { skills: true }); } }), cap(s)))),
  'skills', hinted('skills').map((h) => [h.value.map(cap).join(', '), () => { work.read.skills = [...new Set([...work.read.skills, ...h.value])]; change((x) => x, redraw, { skills: true }); }]));
/** A number of the sheet that nothing else on it bears out. It is only held beside what the app works out. */
const numberField = (k, part, redraw) => says(labelled(`${part} on the sheet`, el('input', { type: 'number', inputmode: 'numeric', value: work.read.said[k] ?? '',
  onChange: (e) => { const n = parseInt(e.target.value, 10); if (Number.isFinite(n)) work.read.said[k] = n; else delete work.read.said[k]; redraw(); } }), `handin:said:${k}`),
k, hinted(k).map((h) => [`${part} ${h.value}`, () => { work.read.said[k] = h.value; redraw(); }]));
/** The story as it goes with them, to put right or to leave out. */
const storyField = () => labelled('Their story', el('textarea', { rows: '6', maxlength: '60000', onInput: (e) => { work.hero.story = e.target.value; } }, work.hero.story || ''), 'handin:story');

/** Only what the PDF did not say. */
function questions(redraw) {
  const { lost, hero } = work;
  const out = [];
  if (lost.has('name')) out.push(nameField(redraw));
  if (lost.has('class') || lost.has('level') || work.asked.has('class')) out.push(...classFields(redraw));
  else hero.classes.forEach((c, i) => { if (!c.subclass || work.asked.has(`sub:${i}`)) { const own = classFields(redraw, i); if (own.length) { work.asked.add(`sub:${i}`); out.push(...own); } } });
  if (lost.has('species')) out.push(speciesField(redraw));
  if (lost.has('background')) out.push(backgroundField(redraw));
  if (lost.has('scores')) out.push(scoreFields(redraw));
  if (lost.has('skills') || hinted('skills').length) out.push(skillFields(redraw));
  for (const [k, part] of NUMBERS) if (hinted(k).length) out.push(numberField(k, part, redraw));
  for (const a of work.hidden) out.push(labelled(`${ABILITY_NAMES[a]} without what they wear`, el('input', { type: 'number', inputmode: 'numeric', min: '3', max: '20', value: String(hero.abilities[a]),
    onChange: (e) => { const n = parseInt(e.target.value, 10); if (n >= 3 && n <= 20) { hero.abilities[a] = n; redraw(); } } }), `handin:own:${a}`));
  if (!lost.has('class')) {
    for (const c of derived(hero)?.choices || []) {
      if (!work.asked.has(c.key) || /increase$/.test(c.key) && Object.keys(work.scores).length === 6) continue;
      out.push(choose(c.name, c.value, c.options.map((o) => [o.key, o.label]), (v) => change((h) => answer(h, c, v), redraw)));
    }
  }
  return out;
}

const ready = () => (!work.hero.name || /^new character$/i.test(work.hero.name) ? 'Give them a name.'
  : work.lost.has('class') ? 'Choose their class.' : Object.keys(work.scores).length < 6 ? 'Fill in the six ability scores.' : '');

function lookOver(redraw) {
  const { hero } = work;
  const asks = questions(redraw);
  const d = derived(hero);
  const why = ready();
  const own = solo() ? [] : (session.me()?.characterIds || []).map((id) => (getState().characters || []).find((c) => c.id === id)).filter(Boolean);
  const say = labelled(solo() ? 'Note' : 'A word to the DM', el('textarea', { rows: '2', maxlength: '1000', onInput: (e) => { work.say = e.target.value; } }, work.say), 'handin:say');
  return [el('p', {}, el('strong', {}, hero.name && !/^new character$/i.test(hero.name) ? hero.name : 'Your character'), ` from ${work.file}`),
    work.pictures ? el('p', { class: 'fine is-warn' }, 'The pages are pictures, and a program read the words in them. Look over every number.') : work.read.filled ? null : el('p', { class: 'fine is-warn' }, 'This PDF has no boxes to fill in, so its words were read. Look over what was found.'),
    asks.length ? el('div', { class: 'handin-asks' }, el('h4', { class: 'sub-head' }, 'This could not be read'),
      el('p', { class: 'muted' }, 'Fill in what you know. The DM sees what is still open.'), el('div', { class: 'grid two' }, asks))
      : el('p', { class: 'build-ready' }, 'Everything could be read.'),
    el('details', { class: 'fold', 'data-keep': 'fold:handin-read' }, el('summary', {}, 'What was read'),
      d ? summary(hero, d) : null,
      el('p', { class: 'fine' }, 'Is something of this wrong? Put it right here.'),
      el('div', { class: 'grid two' }, [work.lost.has('name') ? null : nameField(redraw), ...(work.lost.has('class') || work.lost.has('level') || work.asked.has('class') ? [] : classFields(redraw)),
        work.lost.has('species') ? null : speciesField(redraw), work.lost.has('background') ? null : backgroundField(redraw)].filter(Boolean)),
      work.lost.has('scores') ? null : scoreFields(redraw), work.lost.has('skills') || hinted('skills').length ? null : skillFields(redraw),
      hero.story ? [storyField(), el('p', { class: 'fine' }, solo() ? 'It stays with your hero.' : 'It stays with your hero. The other players do not get it.')] : null),
    work.read.strange.length ? el('p', { class: 'fine is-warn' }, `Not known here: ${work.read.strange.join('; ')}.`) : null,
    own.length ? choose('This is', work.base, own.map((c) => [c.id, `${c.name}, as they are now`]), (v) => { work.base = v || null; }, 'Somebody new') : null,
    solo() ? null : say,
    why ? el('p', { class: 'form-err', role: 'status' }, why) : null,
    el('div', { class: 'btnrow' },
      btn(solo() ? 'Add to my heroes' : 'Hand it in to the DM', () => press(async () => { if (solo()) await addMyself(); else await handIt(); redraw(); }), '', { disabled: Boolean(why) }),
      btn('Leave it', () => press(async () => { const { id } = work; work = null; if (!handins().some((r) => r.id === id && r.state !== 'read')) await handin({ id, do: 'drop' }); redraw(); }), 'ghost'))];
}

async function handIt() {
  const d = derived(work.hero);
  const out = await handin({ id: work.id, do: 'send', base: work.base, say: work.say, hero: { ...work.hero, hp: { max: d?.hp.max || 1 } },
    said: { numbers: work.read.said, strange: work.read.strange, scores: work.scores, skills: work.read.skills, expertise: work.read.expertise, filled: work.read.filled, told: agreed(),
      open: openQuestions(work.hero, d, getState().compendium).map((q) => q.text) } });
  if (!out.ok) throw new Error(out.error || 'It was not handed in. Try again.');
  work = null;
  toast('Handed in. Your DM looks at it.', 'ok');
}

/** On your own nobody has to say yes. They are made to fit the rules all the same. */
async function addMyself() {
  const { hero, changes } = fitToRules(work.hero, sources(), ruleLists());
  const d = derived(hero);
  const made = { ...hero, id: newHeroId(), hp: { max: d.hp.max, current: d.hp.max, temp: 0 } };
  await db.put('characters', made);
  await handin({ id: work.id, do: 'drop' });
  work = null;
  const characters = await db.list('characters');
  setState({ characters });
  const { selectCharacter, go } = await import('../app.js');
  await selectCharacter(made.id);
  toast(changes.length ? `${made.name} is here, and fitted to the rules: ${changes.map((c) => c.text).join(' ')}` : `${made.name} is here.`, 'ok');
  go('build');
}

/** One that came back, or that waits, opened again to change it. */
async function again(rec, redraw) {
  await withPool();
  const s = rec.said || {};
  const d = derived(rec.hero);
  work = { id: rec.id, file: rec.file, hero: structuredClone(rec.hero), base: rec.base || null, say: rec.say || '', told: s.told || [], scores: s.scores || { ...rec.hero.abilities }, lost: new Set(), hidden: [],
    asked: new Set((d?.choices || []).filter((c) => !c.value).map((c) => c.key)),
    read: { said: s.numbers || {}, strange: s.strange || [], skills: s.skills || [], expertise: s.expertise || [], words: '', filled: s.filled !== false } };
  redraw();
}

const STATE = { sent: 'Waits for the DM', back: 'The DM sent it back', approved: 'Approved by the DM' };
const notesList = (notes) => { const rows = NOTE_PARTS.filter(([k]) => notes?.[k]); return rows.length ? el('dl', { class: 'handin-notes' }, rows.map(([k, label]) => el('div', {}, el('dt', {}, label), el('dd', {}, notes[k])))) : null; };

/** The approved sheet as a PDF, with what the DM wrote. */
async function saveApproved(rec) {
  const { heroSheetJson } = await import('../homebrew/sheet.js');
  await withPool();
  const hero = rec.approved;
  const lists = ruleLists();
  const sheet = { ...heroSheetJson(hero, derive(hero, sources()), { species: nameIn(lists.species, hero.species), background: nameIn(lists.backgrounds, hero.background), spells: lists.spells }),
    approved: 'Approved by the DM', notes: [...NOTE_PARTS.filter(([k]) => rec.notes?.[k]).map(([k, about]) => ({ about, text: rec.notes[k] })), ...(rec.changes?.length ? [{ about: 'Fitted to the rules', text: rec.changes.join('\n') }] : []), ...(hero.story ? [{ about: 'Their story', text: hero.story }] : [])] };
  const res = await fetch(`${serverBase()}/api/pdf`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify({ sheet }) });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error || 'The PDF could not be made.');
  saveFile(`${hero.name.replace(/[^\w -]/g, '') || 'character'} approved.pdf`, await res.blob());
}

function mineRow(rec, redraw) {
  const gone = (words) => btn(words, () => press(async () => { const out = await handin({ id: rec.id, do: 'drop' }); if (out.error) throw new Error(out.error); redraw(); }), 'ghost small');
  return el('li', { 'data-handin': rec.id, class: `is-${rec.state}` }, el('strong', {}, rec.hero?.name || rec.file), el('span', { class: `chip${rec.state === 'approved' ? ' ok' : ''}` }, STATE[rec.state]),
    notesList(rec.notes),
    rec.changes?.length ? el('details', { class: 'fold' }, el('summary', {}, 'What was fitted to the rules'), el('ul', {}, rec.changes.map((c) => el('li', {}, c)))) : null,
    el('div', { class: 'btnrow' }, rec.state === 'approved' ? [btn('Save the approved sheet', () => press(() => saveApproved(rec)), 'small'),
      btn('Open my hero', () => press(async () => { const { selectCharacter, go } = await import('../app.js'); setState({ characters: await db.list('characters') }); await selectCharacter(rec.heroId); go('now'); }), 'ghost small'), gone('Put this away')]
      : [btn('Change it', () => press(() => again(rec, redraw)), rec.state === 'back' ? 'small' : 'ghost small'), gone('Take it back')]));
}

/** The pages are pictures, and no words came of them. */
function pictureSteps(redraw) {
  const { out } = pictures;
  const none = out.pictures === 'none';
  return el('section', { class: 'scan-steps', role: 'alert', 'aria-label': 'What to do next' }, el('h4', {}, `${out.file} is a picture of a sheet. What to do next`),
    el('p', {}, none ? 'There are no letters in it to read, and the computer that runs the game has nothing yet that reads words in a picture.' : 'There are no letters in it to read, and no words could be made out in the picture.'),
    el('ol', {},
      el('li', {}, el('strong', {}, 'Bring the sheet as it was saved, not a photo or a scan. '), 'Where you made the character, look for "Export to PDF" or "Download". Choose that file below.'),
      none ? el('li', {}, el('strong', {}, solo() ? 'Or let this computer read pictures. ' : 'Or ask your DM. '), solo() ? 'Install Tesseract, a free program (' : 'With Tesseract, a free program, on their computer (', el('a', { href: INSTALL_PAGE, target: '_blank', rel: 'noopener noreferrer' }, 'how to install it'), '), sheets like this one can be read. Start the app again after that, and choose the file once more.')
        : el('li', {}, el('strong', {}, 'Or make a clearer picture. '), 'Flat, straight, in good light, and the whole page. Then save it as a PDF and choose it below.'),
      el('li', {}, el('strong', {}, 'Or fill it in yourself. '), 'You get the same questions, and nothing is filled in for you. ', btn('Fill it in by hand', () => press(async () => { pictures = null; await use(out, redraw); }), 'small'))));
}

/** For a player, and for somebody who plays alone. */
export function playerHandin(redraw) {
  const box = el('section', { class: 'panel rivets handin', 'aria-label': 'Your character as a PDF' }, el('h3', { tabindex: '-1' }, 'Your character as a PDF'));
  if (reading) { box.append(el('p', { role: 'status' }, `Reading ${reading}...`)); return box; }
  if (work) { box.append(...lookOver(redraw).filter(Boolean)); return box; }
  const rows = handins().filter((r) => r.mine && r.state !== 'read');
  box.append(el('p', { class: 'muted' }, solo() ? 'Have a filled-in character sheet? Bring it, and it becomes a hero here.'
    : 'Have a filled-in character sheet? Hand it in. Your DM looks it over, and you get it back approved, with their notes.'));
  if (rows.length) box.append(el('ul', { class: 'handin-mine' }, rows.map((r) => mineRow(r, redraw))));
  if (trouble) box.append(el('p', { class: 'form-err', role: 'alert' }, trouble));
  if (pictures) box.append(pictureSteps(redraw));
  box.append(labelled(rows.length ? 'Another PDF' : 'Choose the PDF', el('input', { type: 'file', accept: '.pdf,application/pdf', onChange: (e) => take(e.target.files?.[0], redraw) })));
  return box;
}

/* ------------------------------------------------------------------ */
/* the DM                                                              */
/* ------------------------------------------------------------------ */

function summary(hero, d) {
  const lists = ruleLists();
  const row = (k, v) => (v ? el('div', {}, el('dt', {}, k), el('dd', {}, v)) : null);
  const spells = [...(hero.spells?.known || []), ...(hero.spells?.prepared || [])].map((id) => nameIn(lists.spells, id)).filter(Boolean);
  return el('dl', { class: 'handin-hero' }, row('Class', classLine(hero)), row('Species', nameIn(lists.species, hero.species) || 'Not known'), row('Background', nameIn(lists.backgrounds, hero.background) || 'Not known'),
    row('Scores', ABILITIES.map((a) => `${a.toUpperCase()} ${d.abilities[a]}`).join(', ')),
    row('Skills', Object.entries(d.skills).filter(([, s]) => s.proficient).map(([k, s]) => `${cap(k)} ${sign(s.mod)}${s.expertise ? ' (expertise)' : ''}`).join(', ')),
    row('Spells', spells.join(', ')),
    row('Pack', [...(hero.inventory || []).map((i) => `${i.name}${i.qty > 1 ? ` x${i.qty}` : ''}`), ...Object.entries(hero.currency || {}).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${k.toUpperCase()}`)].join(', ')));
}

/** The hero that a yes would make now, with all that was done to fit them. */
function balanced(rec, a) {
  if (a.asIs) return { hero: rec.hero, changes: [], left: [] };
  const lists = ruleLists();
  const out = fitToRules(rec.hero, sources(), lists);
  if (a.points) { const p = fitToPoints(out.hero, sources(), lists); out.hero = p.hero; out.changes = [...out.changes, ...p.changes]; }
  const without = (out.hero.inventory || []).filter((i) => a.out.has(i.name));
  if (without.length) {
    out.hero = { ...out.hero, inventory: out.hero.inventory.filter((i) => !a.out.has(i.name)) };
    out.changes = [...out.changes, { part: 'gear', text: `${inWords(without.map((i) => i.name))} left out.` }];
  }
  return out;
}

function deskCard(rec, redraw) {
  let a = desk.get(rec.id);
  if (!a || a.sentAt !== rec.sentAt) { a = { sentAt: rec.sentAt, notes: a?.notes || {}, asIs: false, points: false, hp: false, out: new Set() }; desk.set(rec.id, a); }
  const { hero, changes, left } = balanced(rec, a);
  const d = derived(hero);
  const box = el('section', { class: 'panel rivets handin handin-desk', 'data-handin': rec.id, 'aria-label': `${rec.hero.name}, handed in by ${rec.by}` },
    el('h3', {}, rec.hero.name), el('p', { class: 'muted' }, `Handed in by ${rec.by}${rec.base ? ', in place of who they play now' : ''}. ${rec.file}`),
    rec.say ? el('blockquote', {}, rec.say) : null);
  if (!d) { box.append(el('p', { class: 'form-err' }, 'This hero could not be worked out here.')); return box; }
  const tick = (label, on, set) => el('label', { class: 'handin-tick' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `handin:${rec.id}:${label}`, onChange: (e) => { set(e.target.checked); redraw(); } }), label);

  const magic = (rec.hero.inventory || []).filter((i) => i.rarity);
  const own = (rec.hero.classes || []).map((c) => (getState().homebrew || []).find((h) => h.id === c.subclass && (h.kind || 'subclass') === 'subclass')).filter(Boolean);
  box.append(el('div', { class: 'handin-fit' }, el('h4', { class: 'sub-head' }, a.asIs ? 'As handed in' : changes.length ? 'Fitted to the rules' : 'Inside the rules'),
    changes.length ? el('ul', {}, changes.map((c) => el('li', {}, c.text))) : a.asIs ? el('p', { class: 'muted' }, 'Nothing was changed.') : el('p', { class: 'muted' }, 'Nothing had to be changed.'),
    left.length ? el('ul', { class: 'is-warn' }, left.map((t) => el('li', {}, `For you to say: ${t}`))) : null,
    tick('Take them as handed in', a.asIs, (v) => { a.asIs = v; }), a.asIs ? null : tick('Also bring the scores to 27 points', a.points, (v) => { a.points = v; })),
  ...own.map((b) => el('div', { class: 'handin-own' }, el('p', {}, el('strong', {}, b.name), ' is homebrew. The balancer tests it in fights, and what you keep there counts for this hero too.'),
    btn(`Balance ${b.name}`, () => press(async () => {
      const { balanceSaved } = await import('../homebrew/homebrew-ui.js');
      toast(`Measuring ${b.name}. The answer comes up in the workshop.`, 'ok');
      balanceSaved(b.id, b.name);
    }), 'ghost small'))),
  a.asIs || !magic.length ? '' : el('fieldset', { class: 'handin-magic' }, el('legend', {}, 'Magic things they may keep'), magic.map((i) => tick(`${i.name} (${i.rarity})`, !a.out.has(i.name), (v) => { if (v) a.out.delete(i.name); else a.out.add(i.name); }))),
  summary(hero, d));

  const told = (rec.said?.told || []).filter((t) => t?.quote);
  if (told.length) box.append(el('details', { class: 'fold', 'data-keep': `fold:${rec.id}:told` }, el('summary', {}, `Not said outright on their pages (${told.length})`),
    el('ul', {}, told.map((t) => el('li', {}, `${t.part}: ${t.name}. The player says so, and the pages say: `, el('q', {}, t.quote))))));
  if (rec.hero.story) box.append(el('details', { class: 'fold', 'data-keep': `fold:${rec.id}:story` }, el('summary', {}, 'Their story'), el('blockquote', {}, rec.hero.story)));
  const rows = compare(rec.said?.numbers, d).filter((r) => !r.same);
  if (rows.length) box.append(el('h4', { class: 'sub-head' }, 'Their PDF says otherwise'), el('table', { class: 'handin-diff' }, el('thead', {}, el('tr', {}, ['', 'Their PDF', 'By the rules'].map((t) => el('th', { scope: 'col' }, t)))),
    el('tbody', {}, rows.map((r) => el('tr', {}, el('th', { scope: 'row' }, r.name), el('td', {}, String(r.pdf)), el('td', {}, String(r.app)))))));
  const hp = rows.find((r) => r.key === 'hp' && r.pdf >= 1 && r.pdf <= 1000);
  if (hp) box.append(tick(`They rolled for it: ${hp.pdf} hit points`, a.hp, (v) => { a.hp = v; }));
  const strange = [...(rec.said?.strange || []).map((t) => `Not known here: ${t}`), ...openQuestions(hero, d, getState().compendium).map((q) => `Still open: ${q.text}`)];
  if (strange.length) box.append(el('details', { class: 'fold', 'data-keep': `fold:${rec.id}:open` }, el('summary', {}, `Not settled yet (${strange.length})`), el('ul', {}, strange.map((t) => el('li', {}, t)))));

  const note = ([k, label]) => labelled(label, el('textarea', { rows: '2', maxlength: '1000', onInput: (e) => { a.notes[k] = e.target.value; } }, a.notes[k] || ''), `handin:${rec.id}:${k}`);
  box.append(note(['all', 'Your notes for the player']), el('details', { class: 'fold', 'data-keep': `fold:${rec.id}:notes` }, el('summary', {}, 'A note on one part'), el('div', { class: 'grid two' }, NOTE_PARTS.slice(1).map(note))));
  const send = (what, words) => press(async () => {
    const out = await handin({ id: rec.id, sentAt: rec.sentAt, notes: a.notes, ...what });
    if (!out.ok) { redraw(); throw new Error(out.error || 'That did not go through. Try again.'); }
    desk.delete(rec.id);
    if (out.heroId) { setState({ characters: await db.list('characters') }); await session.refresh(); }
    toast(words, 'ok');
    redraw();
  });
  box.append(el('div', { class: 'btnrow' },
    btn('Approve', () => send({ do: 'approve', hero: { ...hero, hp: { max: d.hp.max } }, changes: changes.map((c) => c.text), ...(a.hp && hp ? { hp: hp.pdf } : {}) }, `${hero.name} is approved.`)),
    btn('Send it back', () => send({ do: 'back' }, `Sent back to ${rec.by}.`), 'ghost'),
    btn('Save their PDF', () => press(async () => saveFile(rec.file, await pdfOf(rec.id))), 'ghost')));
  return box;
}

/** What waits for the DM, or null when nothing does. */
export function deskHandins(redraw) {
  const rows = handins().filter((r) => r.state === 'sent' && r.hero);
  if (rows.length && !pool) {
    withPool().then(redraw, (err) => toast(err.message, 'bad'));
    return el('div', { class: 'panel rivets handin', role: 'status' }, 'A character was handed in. Getting it ready...');
  }
  return rows.length ? el('div', { class: 'handin-line' }, rows.map((r) => deskCard(r, redraw))) : null;
}

/* ------------------------------------------------------------------ */
/* the word that comes up                                              */
/* ------------------------------------------------------------------ */

let before = null;
function hear() {
  const now = new Map(handins().map((r) => [r.id, `${r.state}/${r.sentAt || ''}`]));
  const dm = session.isDm();
  for (const id of before?.keys() || []) if (!now.has(id)) drop(`handin:${id}`);
  for (const r of handins()) {
    const card = `handin:${r.id}`;
    const wanted = dm ? r.state === 'sent' : r.mine && (r.state === 'back' || r.state === 'approved');
    if (!wanted || solo()) { drop(card); continue; }
    // A player hears of an answer when it comes, and not each time the app opens.
    if (before?.get(r.id) === now.get(r.id) || (!before && !dm)) continue;
    offer({ id: card, kind: 'hero', look: 'handin-word', title: dm ? `${r.by} hands in ${r.hero.name}.` : r.state === 'back' ? `The DM sent ${r.hero.name} back, with a note.` : `The DM approved ${r.hero.name}.`,
      seen: () => Boolean(document.querySelector(`main [data-handin="${r.id}"]`)),
      yes: { label: 'Look', run: async () => { const { go } = await import('../app.js'); go('lobby'); } } });
  }
  before = now;
}

/** Started once, by app.js. */
export async function listen() {
  const feed = live.fromHere();
  await readHandins();
  hear();
  // The table itself is read by app.js at the same news.
  feed.subscribe(['handins', 'table'], async () => {
    await readHandins();
    hear();
    for (const fn of ears) fn();
  });
}
const ears = new Set();
/** Draw again when one of them changed. Returns how to stop. */
export function onHandins(fn) { ears.add(fn); return () => ears.delete(fn); }

