/**
 * A subclass, before and after it is chosen: a card that says what it is, and
 * two of one class side by side. Build and the sheet both show them.
 *
 * Nothing here saves anything. Who opens the comparison says what "Choose"
 * does, or gives nothing and then it only shows.
 */

import { derive } from '../core/derive.js';
import { levelChanges } from '../core/levelup.js';
import { classNamed, el, md, sources } from '../core/store.js';
import { ownPicture } from './art.js';
import { crest } from './classes.js';
import { loadSheet, showSheet } from './kit.js';

const style = () => loadSheet(new URL('./subclass.css', import.meta.url).href).catch(() => {});   // plain without it
const plain = (t) => String(t || '').replace(/\*\*|_/g, '').trim();
/** The first sentence, or as much of it as fits. */
function gist(text, most = 130) {
  const first = /^[\s\S]*?[.!?](?=\s|$)/.exec(plain(text).replace(/\s+/g, ' '))?.[0] || plain(text);
  return first.length <= most ? first : `${first.slice(0, first.lastIndexOf(' ', most))}...`;
}
const byLevel = (sub) => [...(sub.features || [])].filter((f) => f?.name).sort((a, b) => (a.level || 0) - (b.level || 0));

function part(f, now) {
  return el('details', { class: 'sub-part' },
    el('summary', {}, el('strong', {}, f.name), ' ', el('span', { class: 'sub-gist' }, gist(f.text)),
      f.level > now ? el('span', { class: 'sub-later' }, ` From level ${f.level}.`) : null),
    el('div', { class: 'feature-text', html: md(f.text || '') }));
}

const face = (sub, look) => ownPicture(sub, 96) || (look ? crest(look, { size: 56 }) : null);
const head = (sub, look) => el('div', { class: 'sub-head-row' }, face(sub, look), el('div', {},
  el('h4', {}, sub.name), sub.custom || sub.kind ? el('span', { class: 'chip' }, 'homebrew') : null,
  sub.intro ? el('p', { class: 'sub-intro' }, plain(sub.intro).split('\n')[0]) : null));

/** What it is: its picture, what it says of itself, and each thing it gives with its level. `now` is the level in the class. */
export function subclassCard(sub, { look = null, now = 0 } = {}) {
  style();
  const all = byLevel(sub);
  return el('div', { class: 'sub-card', 'data-subclass': sub.id, role: 'group', 'aria-label': `What ${sub.name} is` }, head(sub, look),
    all.length ? el('div', { class: 'sub-parts' }, all.map((f) => part(f, now))) : el('p', { class: 'muted' }, 'Nothing is written down for it yet.'));
}

/** What a subclass changes on this hero's sheet at the level they are: { name: { from, to } }. */
function counted(hero, index, id) {
  const as = (subclass) => {
    const copy = structuredClone(hero);
    copy.classes[index].subclass = subclass;
    return derive(copy, sources());
  };
  try { return new Map(levelChanges(as(null), as(id)).rows.map((r) => [r.name, r])); } catch { return new Map(); }
}

/**
 * Two of `list` side by side. `first` is the one to start from. `hero` and
 * `index` say on whose sheet, and in which of their classes. `onPick(id)` is
 * the button under each; without it nothing can be chosen here.
 */
export async function compareSubclasses(list, { first = null, hero, index = 0, look = null, onPick = null }) {
  await style();
  const entry = hero.classes[index];
  let left = list.some((s) => s.id === first) ? first : list[0].id;
  let right = list.find((s) => s.id !== left).id;
  return showSheet(`Two ${classNamed(entry.class)} subclasses`, (done) => {
    const box = el('div', { class: 'sub-compare' });
    const draw = (focus = null) => {
      const two = [left, right].map((id) => list.find((s) => s.id === id));
      const pick = (side, value, other, set) => el('select', { 'aria-label': side, onChange: (e) => { set(e.target.value); draw(side); } },
        list.map((s) => el('option', { value: s.id, selected: s.id === value, disabled: s.id === other }, s.name)));
      const levels = [...new Set(two.flatMap((s) => byLevel(s).map((f) => f.level || 1)))].sort((a, b) => a - b);
      const sums = two.map((s) => counted(hero, index, s.id));
      const names = [...new Set(sums.flatMap((m) => [...m.keys()]))];
      const row = (title, cells) => [el('h4', { class: 'sub-row' }, title), ...cells.map((c, i) => el('div', { class: 'sub-cell', role: 'group', 'aria-label': `${two[i].name}, ${title}` }, c))];
      box.replaceChildren(
        pick('First subclass', left, right, (v) => { left = v; }), pick('Second subclass', right, left, (v) => { right = v; }),
        ...two.map((s) => el('div', { class: 'sub-cell' }, head(s, look))),
        ...(names.length ? row(`On your sheet at level ${entry.level}`, sums.map((m) => names.map((n) => el('p', { class: 'sub-sum' }, `${n}: `,
          m.has(n) ? [el('strong', {}, String(m.get(n).to)), el('span', { class: 'muted' }, `, now ${m.get(n).from}`)] : el('span', { class: 'muted' }, 'as it is now'))))) : []),
        ...levels.flatMap((lv) => row(`Level ${lv}`, two.map((s) => {
          const here = byLevel(s).filter((f) => (f.level || 1) === lv);
          return here.length ? here.map((f) => part(f, 20)) : el('p', { class: 'muted' }, 'Nothing new');
        }))),
        ...(onPick ? two.map((s) => el('button', { type: 'button', class: 'act', disabled: s.id === entry.subclass,
          onClick: () => { done(null); onPick(s.id); } }, s.id === entry.subclass ? `${s.name} is yours` : `Choose ${s.name}`)) : []));
      if (focus) box.querySelector(`[aria-label="${focus}"]`).focus();
    };
    draw();
    return box;
  });
}

/** The button for it. Null with fewer than two to look at. */
export const compareButton = (list, how) => (list.length < 2 ? null
  : el('button', { type: 'button', class: 'act ghost small', 'data-look': 'compare', onClick: () => compareSubclasses(list, how()) }, 'Compare two subclasses'));
