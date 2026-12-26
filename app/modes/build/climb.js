/**
 * One level, taken on a copy of the hero.
 *
 * Which class, the hit points, what the level gives, what it asks. The hero is
 * written once, at the end, so nobody at the table sees half a level, and
 * stopping in the middle leaves nothing behind.
 */

import { cap, el, getState, md, toast } from '../../core/store.js';
import { log, newFeatures } from '../../core/events.js';
import { roll } from '../../core/dice.js';
import { applied, buildDiff } from '../../core/buildback.js';
import { levelChanges, openQuestions, raise } from '../../core/levelup.js';
import { multiclassOptions } from '../../core/rules2024.js';
import { draw, field, picker, setDraft, sheet, theDraft, update } from './bench.js';
import { choiceField, featBox, subclassField } from './choices.js';
import { skillsPanel } from './skills.js';
import { spellsPanel } from './spells.js';

const KEY = 'toonanvil.rolled';
const total = (ch) => (ch.classes || []).reduce((n, c) => n + (Number(c.level) || 0), 0);

/* A roll stands, also when the page is left and opened again. */
const rolls = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { return {}; } };
const rollKey = (ch, at, level) => `${ch.id}|${ch.classes[at].class}|${level}`;
function keepRoll(key, n) {
  const all = Object.entries({ ...rolls(), [key]: n }).slice(-100);
  try { localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(all))); } catch { /* until the page is closed */ }
}

/** May this hero go up one level? `most` is the level the DM has granted. */
export const canClimb = (ch, most = 20) => total(ch) < Math.min(20, most ?? 20);

/** Open the page: the hero one level up in the class at `at`, or in a new one. */
export function startLevel(at = 0, newClass = null) {
  const { character: ch } = getState();
  const base = structuredClone(ch);
  const key = newClass ? `${ch.id}|${newClass}|1` : rollKey(ch, at, (Number(ch.classes[at].level) || 0) + 1);
  const { hero, index } = raise(base, at, newClass, rolls()[key] || null);
  setDraft({ hero, was: ch, wasDerived: getState().derived, at: index, newClass });
  draw();
}

export function stopLevel() { setDraft(null); draw(); }

async function rollHitPoints(die) {
  const d = theDraft();
  const entry = d.hero.classes[d.at];
  const n = roll(`1d${die}`).total;
  keepRoll(rollKey(d.hero, d.at, entry.level), n);
  await update((c) => { const e = c.classes[d.at]; e.rolls = { ...(e.rolls || {}), [e.level]: n }; return c; });
  await log('journal', { text: `${d.hero.name} rolled a d${die} for hit points at level ${total(d.hero)}: ${n}.` }, { characterId: d.hero.id });
}

/** Write it down, all at once. Only what the level changed: the hero may have been hit meanwhile. */
async function finish() {
  const d = theDraft();
  const asked = [...d.wasDerived.choices, ...d.derived.choices].map((c) => c.key);
  const diff = buildDiff(d.was, d.hero, asked);
  const entry = d.hero.classes[d.at];
  setDraft(null);
  try {
    let stale = false;
    await update((c) => { const next = applied(c, diff); stale = !next; return next || c; });
    if (stale) { toast('This hero was changed somewhere else in the meantime. Take the level again.', 'warn'); return; }
  } catch (err) {
    setDraft(d);                    // refused, and why was said. The answers are still here
    draw();
    throw err;
  }
  await log('level_up', { level: total(d.hero), class: entry.class }, { characterId: d.hero.id });
  const features = newFeatures(d.wasDerived, d.derived);
  if (features.length) await log('feature_gained', { features }, { characterId: d.hero.id });
  toast(`${d.hero.name} is level ${total(d.hero)}`, 'ok');
}

/** The rows and the features of a level, for this page and for the guide in Build. */
export function gainsOf(was, derived) {
  const { rows, features } = levelChanges(was, derived);
  const out = [el('div', { class: 'grid stats rises' }, rows.map((r) => el('div', { class: 'stat' }, el('div', { class: 'k' }, r.name),
    el('div', { class: 'v' }, r.to), el('div', { class: 'sub' }, `was ${r.from}`))))];
  if (features.length) {
    out.push(el('h4', { class: 'sub-head' }, 'New features'), ...features.map((f) => el('details', { class: 'fold', 'data-keep': `build:gain:${f.origin}:${f.name}` },
      el('summary', {}, `${f.name} (${f.origin})`), el('div', { class: 'fold-text', html: md(f.text || '') }))));
  }
  return out;
}

export function levelPage() {
  const d = theDraft();
  const { compendium, homebrew } = getState();
  const { character: hero, derived } = sheet();
  const entry = hero.classes[d.at];
  const cls = (compendium.classes || []).find((c) => c.id === String(entry.class).toLowerCase());
  const page = [];

  const top = el('div', { class: 'panel rivets accent', id: 'level-page' }, el('span', { class: 'lvl accent' }, 'Level up'),
    el('h3', { tabindex: '-1' }, `${hero.name}, level ${total(d.was)} to ${total(hero)}`),
    el('p', { class: 'muted' }, 'Nothing is saved until you finish.'));
  if (d.newClass || (d.was.classes || []).length > 1) {
    top.append(el('div', { class: 'joined gap-below', role: 'group', 'aria-label': 'Which class goes up' },
      d.was.classes.map((c, i) => el('button', { type: 'button', 'aria-pressed': String(!d.newClass && i === d.at), onClick: () => startLevel(i) },
        `${cap(c.class)} ${c.level} to ${c.level + 1}`))));
  }
  top.append(anotherClass(d.was, d.wasDerived, compendium, d.newClass, (id) => startLevel(0, id)));

  // --- hit points
  const die = cls?.hitDie || 8;
  const fixed = Math.floor(die / 2) + 1;
  const rolled = entry.rolls?.[entry.level];
  top.append(el('h4', { class: 'sub-head' }, 'Hit points'));
  if (hero.hp?.override) {
    top.append(el('p', { class: 'muted' }, `They are set by hand to ${hero.hp.override}, on Play. The level does not change that.`));
  } else if (rolled) {
    top.append(el('p', {}, el('b', {}, `Rolled ${rolled} on a d${die}. `), `That makes ${derived.hp.max - d.wasDerived.hp.max} more hit points in all. The roll stands.`));
  } else {
    top.append(el('p', {}, `The fixed number for a ${cls?.name || 'hero'} is ${fixed}, and that is what is counted. Or roll, and the roll stands.`),
      el('button', { type: 'button', class: 'act ghost small', onClick: () => rollHitPoints(die) }, `Roll a d${die}`));
  }
  top.append(el('h4', { class: 'sub-head' }, 'What it gives'), ...gainsOf(d.wasDerived, derived));
  page.push(top);

  // --- what it asks. Something answered stays on the page: it can be changed until the end.
  const settled = new Set(d.wasDerived.choices.filter((c) => c.value).map((c) => c.key));
  const asks = derived.choices.filter((c) => !settled.has(c.key));
  const box = el('div', { class: 'panel rivets' }, el('h3', {}, 'What it asks'));
  const subAt = Math.min(...(cls?.subclasses || []).flatMap((s) => s.features.map((f) => f.level)));
  if (!d.was.classes[d.at]?.subclass || d.newClass) {
    if (entry.level >= subAt) box.append(el('div', { class: 'grid two' }, subclassField(entry, d.at, compendium, homebrew)));
  }
  const plain = asks.filter((c) => c.panel !== 'feats');
  if (plain.length) box.append(el('div', { class: 'grid two' }, plain.map(choiceField)));
  const feats = asks.filter((c) => c.panel === 'feats');
  for (const c of feats.filter((x) => !x.parent || !feats.some((y) => y.key === x.parent))) box.append(featBox(c, feats, compendium.feats || []));
  const open = openQuestions(hero, derived, compendium);
  if (box.children.length > 1) page.push(box);
  if (d.skills ||= open.some((q) => q.key === 'skills')) page.push(skillsPanel(hero, compendium));
  const book = (s) => JSON.stringify([s?.budget, s?.slots?.length, s?.pact?.lvl]);
  if (book(d.wasDerived.spellcasting) !== book(derived.spellcasting) || open.some((q) => q.key === 'spells')) page.push(spellsPanel(hero, compendium));

  // --- done
  const foot = el('div', { class: 'panel rivets', id: 'level-foot' });
  if (open.length) foot.append(el('p', {}, el('b', {}, 'Still to choose: '), `${open.map((q) => q.text).join(', ')}.`));
  foot.append(el('div', { class: 'btnrow' },
    el('button', { type: 'button', class: `act${open.length ? ' ghost' : ''}`, onClick: finish }, open.length ? 'Save now, answer later' : `Finish level ${total(hero)}`),
    el('button', { type: 'button', class: 'act ghost', onClick: stopLevel }, 'Cancel')));
  page.push(foot);
  return page.filter(Boolean);
}

/** The other classes, open or closed and why. `take` gets the id of the one chosen. */
export function anotherClass(ch, derived, compendium, chosen, take) {
  const options = multiclassOptions(ch, derived?.abilities || {}, compendium.classes || []);
  const open = options.filter((o) => o.ok);
  const box = el('details', { class: 'fold another-class', 'data-keep': 'build:another', open: Boolean(chosen), 'data-opened': String(Boolean(chosen)) },
    el('summary', {}, '+ Multiclass'),
    el('p', { class: 'fine' }, 'A second class asks for 13 in its main ability, and in that of the class you have.'));
  if (open.length) {
    box.append(field('Another class', picker(open, chosen, (id) => id && take(id), 'Choose a class')));
  }
  if (options[0]?.mine) box.append(el('p', { class: 'fine is-warn' }, `No second class yet: ${options[0].mine}.`));
  const closed = options.filter((o) => o.why);
  if (closed.length) {
    box.append(el('ul', { class: 'closed-classes' }, closed.map((o) => el('li', {}, el('b', {}, o.name), ` ${o.why}`,
      o.near ? el('span', { class: 'chip' }, 'one point short') : null))));
  }
  return box;
}
