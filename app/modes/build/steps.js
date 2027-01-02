/**
 * Build, one step at a time: the same panels as the whole page, in the order
 * in which a hero is thought up, with a card for each species and background,
 * and what every pick does to the numbers.
 *
 * Nothing here knows a rule. What is still open comes from core/levelup.js, and
 * a question goes to the step of whatever asks it: the species, the background
 * or the class.
 */

import { el, getState, sources } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import { derive } from '../../core/derive.js';
import { ABILITIES, ABILITY_NAMES, STANDARD_ARRAY, scoreOrder } from '../../core/rules2024.js';
import { levelChanges, openQuestions } from '../../core/levelup.js';
import { backgroundGifts } from '../../core/feats.js';
import { PRIORITY } from '../../homebrew/sheet.js';
import { isPhone } from '../../ui/layers.js';
import { art, ownPicture } from '../../ui/art.js';

const KEY = 'toonanvil.build.way';
const STEPS = [
  ['class', 'Class', 'What they do best. You can change it for as long as you are building.'],
  ['background', 'Background', 'What they did before. It gives a feat, two skills, a tool, and what raises their scores.'],
  ['species', 'Species', 'Who their people are.'],
  ['scores', 'Ability scores', 'What they are good and bad at.'],
  ['skills', 'Skills', 'What they have practised.'],
  ['picks', 'Class choices', 'What the class lets them choose.'],
  ['spells', 'Spells', 'What they can cast.'],
  ['gear', 'Gear', 'What they carry on the first day.'],
  ['check', 'Name and check', 'Give them a name, and look them over.'],
];

// On the screen only: which hero, which step, how it began, and the numbers before the last pick.
let at = { id: null, step: 'class', way: null, was: null, now: null };
let past = [];                 // [{ id, hero }], the hero before each pick, the newest last
const fresh = new Set();         // heroes that had no name or no scores yet when they were here
let ahead = null;              // { id, cls, more }

const said = () => { try { return localStorage.getItem(KEY); } catch { return null; } };

/** "steps" or "page" for this hero: what this device chose, or steps while something is open. */
export function wayOf(ch, compendium) {
  if (at.id !== ch.id) {
    // On a phone the one page is nine screens long.
    const way = said() || (isPhone() || openQuestions(ch, getState().derived, compendium).length ? 'steps' : 'page');
    at = { id: ch.id, step: 'class', way, was: null, now: null };
    ahead = null;
  }
  return at.way;
}

export function wayRow(redraw) {
  const pick = (way, words) => el('button', { type: 'button', 'aria-pressed': String(at.way === way), onClick: () => {
    at.way = way;
    try { localStorage.setItem(KEY, way); } catch { /* it holds until the page is closed */ }
    redraw();
  } }, words);
  return el('div', { class: 'joined build-way', role: 'group', 'aria-label': 'How to build' }, pick('steps', 'Step by step'), pick('page', 'All on one page'));
}

/* ------------------------------------------------------------------ */
/* taking a pick back                                                  */
/* ------------------------------------------------------------------ */

// What has been paid, rolled or fought is no pick, and stays as it is.
const PICKS = ['name', 'species', 'background', 'classes', 'abilities', 'abilityMethod', 'abilityBonuses', 'skills', 'expertise', 'feats', 'spells', 'choices'];
// A choice that a rest may change is kept with the stances.
const restPicks = () => (getState().derived?.choices || []).filter((c) => c.changes).map((c) => c.key);
const picksOf = (ch) => JSON.stringify([...PICKS.map((k) => ch[k]), ...restPicks().map((k) => ch.toggles?.[k])]);

/** Before a pick is saved. */
export function remember(ch) {
  past = [...past.filter((p) => p.id === ch.id), { id: ch.id, hero: structuredClone(ch) }].slice(-20);
}
/** `was`, which before() gave, was taken back. */
export const undone = (was) => { past = past.slice(0, Math.max(0, past.findIndex((p) => p.hero === was))); };

/** `now` with the picks of `was`. */
export function takenBack(now, was) {
  const next = { ...now };
  for (const k of PICKS) {
    if (was[k] === undefined) delete next[k]; else next[k] = structuredClone(was[k]);
  }
  next.toggles = { ...(now.toggles || {}) };
  for (const k of restPicks()) {
    if (was.toggles?.[k] === undefined) delete next.toggles[k]; else next.toggles[k] = was.toggles[k];
  }
  return next;
}

/** The hero before the last pick that changed anything, or null. A pick that is still being saved looks like none: it stays on the list. */
export function before(ch) {
  if (past.some((p) => p.id !== ch.id)) past = [];
  const now = picksOf(ch);
  return past.findLast((p) => picksOf(p.hero) !== now)?.hero || null;
}

/* ------------------------------------------------------------------ */
/* the numbers                                                         */
/* ------------------------------------------------------------------ */

/** The armour of an ordinary foe at a level: 13, and one more for every three levels. */
export const usualAC = (level) => 13 + Math.floor((level || 1) / 3);
/** How often a d20 with this bonus hits it, in percent. A 1 misses and a 20 hits. */
export const hitsIn100 = (bonus, ac) => 5 * Math.max(1, Math.min(19, 21 - ac + bonus));

export function numbersOf(d) {
  if (!d) return [];
  const best = Math.max(...d.attacks.map((a) => a.attackBonus), d.spellcasting?.attackBonus ?? -9);
  const ac = usualAC(d.level);
  return [['HP', String(d.hp.max), 'hit points'], ['AC', String(d.ac), 'how hard they are to hit'],
    [`Hits AC ${ac}`, `${hitsIn100(best, ac)}%`, 'how often their best attack hits an ordinary foe of this level'],
    d.spellcasting ? ['Spell DC', String(d.spellcasting.saveDc), 'what a target has to roll against a spell'] : null,
    ['Speed', `${d.speeds.walk} ft`, 'in one turn']].filter(Boolean);
}

function strip() {
  const now = numbersOf(getState().derived);
  const text = JSON.stringify(now);
  if (at.now && at.now !== text) at.was = at.now;
  at.now = text;
  const was = new Map(JSON.parse(at.was || '[]').map(([k, v]) => [k, v]));
  return el('dl', { class: 'build-numbers', 'aria-label': 'What this makes them' }, now.map(([k, v, what]) => {
    const old = was.get(k);
    return el('div', { title: what, class: old && old !== v ? 'is-new' : null }, el('dt', {}, k), el('dd', {}, v, old && old !== v ? el('small', {}, `was ${old}`) : null));
  }));
}

/* ------------------------------------------------------------------ */
/* which question goes where                                           */
/* ------------------------------------------------------------------ */

/** The step a choice belongs to, by whatever asks for it. */
function homeOf(c, all) {
  let top = c;
  while (top.parent && all.some((x) => x.key === top.parent)) top = all.find((x) => x.key === top.parent);
  if (/^background:increase/.test(top.key)) return 'scores';
  if (/^expertise/.test(top.group || '')) return 'skills';
  if (/^Species/.test(top.from || '') || /^(feat:)?species/.test(top.key)) return 'species';
  if (/^Background/.test(top.from || '') || /^feat:background/.test(top.key)) return 'background';
  return 'picks';
}

/** What is open at each step: { step: [{ key, text }] }. */
export function openAt(ch, derived, compendium, scoresLeft) {
  const all = derived?.choices || [];
  const out = Object.fromEntries(STEPS.map(([id]) => [id, []]));
  for (const q of openQuestions(ch, derived, compendium)) {
    const c = all.find((x) => x.key === q.key);
    const step = q.key === 'skills' || q.key === 'spells' || q.key === 'species' || q.key === 'background' ? q.key
      : /^subclass:/.test(q.key) ? 'class' : c ? homeOf(c, all) : 'picks';
    out[step].push(q);
  }
  if (scoresLeft) out.scores.unshift({ key: 'scores', text: scoresLeft });
  if (!ch.startingEquipment && !(ch.inventory || []).length) out.gear.push({ key: 'gear', text: 'Starting equipment' });
  if (!ch.name || /^new character$/i.test(ch.name)) out.check.push({ key: 'name', text: 'A name' });
  return out;
}

/* ------------------------------------------------------------------ */
/* cards                                                               */
/* ------------------------------------------------------------------ */

const plain = (t) => String(t || '').replace(/\*\*|_/g, '');
const short = (t, n = 150) => { const s = plain(t).split('\n')[0]; return s.length <= n ? s : `${s.slice(0, s.lastIndexOf(' ', n))}...`; };

function pickCard({ picture, name, facts, mine, more, onPick }) {
  return el('button', { type: 'button', class: `class-card pick-card${mine ? ' is-mine' : ''}`, 'aria-pressed': String(mine), onClick: () => { if (!mine) onPick(); } },
    picture, el('span', { class: 'gallery-name' }, name), mine ? el('span', { class: 'chip accent gallery-mine' }, 'Yours') : null,
    el('span', { class: 'gallery-facts' }, facts.filter(([, b]) => b).map(([a, b]) => el('span', {}, el('b', {}, a), ` ${b}`)), mine ? more : null));
}

const line = (text, name) => new RegExp(`\\*\\*${name}:\\*\\*\\s*([^\\n]+)`).exec(text || '')?.[1];

function speciesCards(ch, list, t) {
  return el('div', { class: 'pick-cards' }, list.map((s) => pickCard({
    picture: ownPicture(s) || art('species', `${s.id}-female`, 64), name: t.marked(s).name, mine: s.id === ch.species, onPick: () => t.pickSpecies(s.id),
    facts: [['Speed', s.speed || line(s.text, 'Speed')], ['Size', String(s.size || line(s.text, 'Size') || '').replace(/\s*\(.*/, '')],
      ['Has', (s.traits || []).map((x) => x.name).join(', ')]],
    more: (s.traits || []).map((x) => el('span', { class: 'pick-more' }, el('b', {}, `${x.name}.`), ` ${short(x.text)}`)),
  })));
}

function backgroundCards(ch, list, t) {
  const order = orderFor(ch, t.compendium);
  return el('div', { class: 'pick-cards' }, list.map((b) => {
    const raises = String(b.abilityScores || '').split(/,\s*/).filter(Boolean);
    const helps = order.slice(0, 2).some((a) => raises.includes(ABILITY_NAMES[a]));
    return pickCard({ picture: ownPicture(b) || art('backgrounds', b.id, 64), name: t.marked(b).name, mine: b.id === ch.background, onPick: () => t.pickBackground(b.id),
      facts: [['Raises', raises.join(', ')], ['Feat', String(b.feat || '').replace(/\s*\(see .*/, '')], ['Skills', backgroundGifts(b).skills.join(', ')],
        ['Tool', b.toolProficiency], [helps && raises.length ? 'Good' : '', helps && raises.length ? `for a ${t.className(ch)}` : null]] });
  }));
}

/* ------------------------------------------------------------------ */
/* scores that suit the class                                          */
/* ------------------------------------------------------------------ */

function orderFor(ch, compendium) {
  const entry = ch.classes?.[0];
  const id = String(entry?.class).toLowerCase();
  const cls = (compendium.classes || []).find((c) => c.id === id);
  if (PRIORITY[id] && !cls?.custom) return PRIORITY[id];
  return cls ? scoreOrder(cls, entry, compendium.homebrew || []) : ABILITIES;
}

/** The six numbers set where the class wants them, highest first. `pool` is what there is to give. */
export function suited(order, pool = STANDARD_ARRAY) {
  const numbers = [...pool].sort((a, b) => b - a);
  return Object.fromEntries(order.map((a, i) => [a, numbers[i]]));
}

function suggestRow(ch, t) {
  if (ch.abilityMethod === 'manual') return null;
  if (ch.abilityMethod === 'roll' && ch.abilityRolls?.length !== 6) return null;
  const order = orderFor(ch, t.compendium);
  const want = suited(order, ch.abilityMethod === 'roll' ? ch.abilityRolls : STANDARD_ARRAY);
  const has = ABILITIES.every((a) => ch.abilities?.[a] === want[a]);
  return el('div', { class: 'panel rivets build-suggest' }, el('p', {}, el('strong', {}, `A ${t.className(ch)} leans on ${ABILITY_NAMES[order[0]]}, then ${ABILITY_NAMES[order[1]]}.`),
    ' Not sure? Start from these, and change what you like.'),
  el('button', { type: 'button', class: 'act small', disabled: has, onClick: () => t.update({ abilities: want }) }, has ? 'These are set' : `Set them for a ${t.className(ch)}`));
}

/* ------------------------------------------------------------------ */
/* looking ahead                                                       */
/* ------------------------------------------------------------------ */

/** What more levels would bring. Nothing is saved: the hero is worked out on a copy. */
export function lookAhead(ch, compendium, redraw) {
  const { derived } = getState();
  const total = (ch.classes || []).reduce((n, x) => n + (x.level || 0), 0);
  if (!derived || total >= 20) return null;
  if (ahead?.id !== ch.id) ahead = { id: ch.id, open: false, cls: String(ch.classes?.[0]?.class).toLowerCase(), more: 1 };
  const box = el('details', { class: 'fold look-ahead', open: ahead.open ? 'open' : null }, el('summary', {}, 'Look ahead: what would more levels bring?'));
  box.addEventListener('toggle', () => { if (ahead.open !== box.open) { ahead.open = box.open; if (box.open) redraw(); } });
  if (!ahead.open) return box;
  const more = Math.min(ahead.more, 20 - total);
  const hero = structuredClone(ch);
  const row = hero.classes.find((x) => String(x.class).toLowerCase() === ahead.cls);
  if (row) row.level += more; else hero.classes.push({ class: ahead.cls, subclass: null, level: more });
  let then = null;
  try { then = derive(hero, sources()); } catch { /* said below */ }
  const pick = (label, value, options, onPick) => el('label', { class: 'field' }, label, el('select', { 'aria-label': label, 'data-keep': `ahead:${label}`, onChange: (e) => { onPick(e.target.value); redraw(); } },
    options.map(([v, words]) => el('option', { value: String(v), selected: String(v) === String(value) }, words))));
  box.append(el('p', { class: 'fine' }, 'This only shows you. Your hero stays as they are.'), el('div', { class: 'grid two' },
    pick('More levels of', ahead.cls, (compendium.classes || []).map((c) => [c.id, c.name]), (v) => { ahead.cls = v; }),
    pick('How many', more, Array.from({ length: 20 - total }, (_, i) => [i + 1, `${i + 1}, to level ${total + i + 1}`]), (v) => { ahead.more = Number(v); })));
  if (!then) { box.append(el('p', { class: 'muted' }, 'That could not be worked out.')); return box; }
  const { rows, features } = levelChanges(derived, then);
  box.append(el('div', { class: 'grid stats rises' }, rows.map((r) => el('div', { class: 'stat' }, el('div', { class: 'k' }, r.name), el('div', { class: 'v' }, r.to), el('div', { class: 'sub' }, `now ${r.from}`)))),
    ...features.map((f) => el('details', { class: 'fold' }, el('summary', {}, `${f.name} (${f.origin})`), el('p', { class: 'fold-text' }, plain(f.text)))));
  return box;
}

/* ------------------------------------------------------------------ */
/* the steps                                                           */
/* ------------------------------------------------------------------ */

/**
 * `t` is what build.js lends: its panels and its ways to save.
 * Returns the nodes to put on the page.
 */
export function stepsView(ch, t) {
  const { derived } = getState();
  const { compendium, lists } = t;
  const all = derived?.choices || [];
  const open = openAt(ch, derived, compendium, t.scoresLeft(ch));
  if (open.check.length || open.scores.length) fresh.add(ch.id);
  const openSheet = () => {
    if (!Object.values(open).some((x) => x.length) && fresh.delete(ch.id)) sfx.play('hero-ready');
    t.openSheet();
  };
  const spells = t.spells();
  const mine = (step) => all.filter((c) => homeOf(c, all) === step);
  const there = STEPS.filter(([id]) => (id === 'spells' ? Boolean(spells) : id === 'picks' ? mine('picks').length > 0 : true));
  let n = there.findIndex(([id]) => id === at.step);
  if (n < 0) { n = Math.max(0, there.findIndex(([id]) => STEPS.findIndex((s) => s[0] === id) >= STEPS.findIndex((s) => s[0] === at.step))); at.step = there[n][0]; }
  const [id, name, about] = there[n];

  const to = (step) => {
    at.step = step;
    t.redraw();
    const head = document.querySelector('.build-step-head');
    head?.scrollIntoView({ block: 'start' });
    head?.querySelector('h3')?.focus({ preventScroll: true });
  };

  const choices = (step) => {
    const here = mine(step);
    return here.length ? el('div', { class: 'panel rivets' }, el('h3', {}, step === 'scores' ? 'What your background raises' : step === 'skills' ? 'Expertise' : here.every((c) => c.value) ? 'What they chose' : 'Still theirs to choose'), t.choiceBoxes(here)) : null;
  };
  const body = {
    class: () => [t.gallery(), t.classes(), lookAheadPanel(ch, t)],
    background: () => [el('div', { class: 'panel rivets' }, backgroundCards(ch, lists.backgrounds, t)), choices('background'), el('div', { class: 'panel rivets' }, t.tongues())],
    species: () => [el('div', { class: 'panel rivets' }, speciesCards(ch, lists.species, t)), choices('species')],
    scores: () => [suggestRow(ch, t), t.scores(), choices('scores')],
    skills: () => [t.skills(), choices('skills')],
    picks: () => [choices('picks')],
    spells: () => [spells],
    gear: () => [t.gear()],
    check: () => [el('div', { class: 'panel rivets' }, t.name(), leftList(open, there, to)), t.features()],
  }[id]();

  const left = open[id].length;
  const head = el('div', { class: 'panel rivets build-step-head' },
    el('ol', { class: 'build-steps', 'aria-label': 'Steps' }, there.map(([s, label], i) => el('li', {}, el('button', {
      type: 'button', class: `${s === id ? 'is-here ' : ''}${open[s].length ? '' : 'is-done'}`, ...(s === id ? { 'aria-current': 'step' } : {}),
      'aria-label': `Step ${i + 1}, ${label}: ${open[s].length ? `${open[s].length} open` : 'done'}`, onClick: () => to(s),
    }, el('span', { class: 'build-dot', 'aria-hidden': 'true' }, open[s].length ? String(i + 1) : '\u2713'), el('span', { class: 'build-word', 'aria-hidden': 'true' }, label))))),
    el('p', { class: 'eyebrow' }, `Step ${n + 1} of ${there.length}`), el('h3', { tabindex: '-1' }, name), el('p', { class: 'muted' }, about),
    left ? el('p', { class: 'build-left' }, `Still open here: ${open[id].map((q) => q.text).join(', ')}.`) : null);

  const last = before(ch);
  const foot = el('div', { class: 'build-foot' }, strip(), el('div', { class: 'build-go' },
    el('button', { type: 'button', class: 'act ghost', 'data-keep': 'build:back', disabled: n === 0, onClick: () => to(there[n - 1][0]) }, 'Back'),
    el('button', { type: 'button', class: 'act ghost', 'data-keep': 'build:undo', disabled: !last, onClick: t.undo }, 'Undo'),
    n < there.length - 1
      ? el('button', { type: 'button', class: 'act build-next', 'data-keep': 'build:next', onClick: () => to(there[n + 1][0]) }, `Next: ${there[n + 1][1]}`)
      : el('button', { type: 'button', class: 'act build-next', 'data-keep': 'build:next', onClick: openSheet }, 'Open the sheet')));
  return el('section', { class: 'build-by-steps', 'aria-label': 'Step by step' }, head, ...body.filter(Boolean), foot);
}

function lookAheadPanel(ch, t) {
  const box = lookAhead(ch, t.compendium, t.redraw);
  return box ? el('div', { class: 'panel rivets' }, box) : null;
}

/** All that is open, each a way to its step. */
function leftList(open, there, to) {
  const rows = there.flatMap(([id, label]) => open[id].map((q) => el('button', { type: 'button', class: 'question', onClick: () => to(id) }, `${label}: ${q.text}`)));
  return rows.length ? el('div', {}, el('h4', { class: 'sub-head' }, 'Still to choose'), el('div', { class: 'questions' }, rows))
    : el('p', { class: 'build-ready' }, 'Nothing is open. This hero is ready to play.');
}

