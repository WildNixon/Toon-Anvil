/**
 * A second class: which one is asked first, then what it would bring, and only
 * "Take it" saves anything. At a table a granted level is spent by the save, so
 * nothing may be saved before the player has said which class it is.
 */

import { derive } from '../../core/derive.js';
import { levelChanges } from '../../core/levelup.js';
import { lacks13, trainingSaid } from '../../core/rules2024.js';
import { classNamed, el, getState, inWords, md, sources } from '../../core/store.js';
import { showSheet } from '../../ui/kit.js';

const idOf = (entry) => String(entry?.class).toLowerCase();

/** Why this hero may not take a class beside those of `had`, or ''. `loose`: the DM lifted the limits. */
export function whyNotClass(cls, { classes, had, abilities, loose = false }) {
  if (loose || !abilities) return '';
  const mine = had.map((x) => classes.find((c) => c.id === idOf(x))).find((c) => c && lacks13(c, abilities));
  if (mine) return `Your ${mine.name} needs ${lacks13(mine, abilities)}`;
  const lack = lacks13(cls, abilities);
  return lack ? `Needs ${lack}` : '';
}

/** "Trains you in Martial weapons, Shields." A second class brings fewer than a first one. */
function trainsIn(cls) {
  const { weapons, armour, tools } = trainingSaid(cls, true);
  const said = [weapons, armour, tools.replace(/^Choose 1 /, 'one ')].filter((x) => x && !/^none$/i.test(x));
  return said.length ? `Trains you in: ${said.join('. ')}.` : 'It brings no training with weapons, armour or tools.';
}

/**
 * The sheet that asks. `t` is lent by build.js: { classes, marked, goodAt,
 * picture, loose, spends, take(id) }. `spends`: a level the DM granted goes with it.
 */
export function askSecondClass(ch, t) {
  return showSheet('Add a class', (done) => {
    const box = el('div', { class: 'second-class' });
    const { derived } = getState();
    const had = ch.classes || [];

    const list = () => {
      const left = t.classes.filter((c) => !had.some((x) => idOf(x) === c.id))
        .map((cls) => ({ cls, why: whyNotClass(cls, { classes: t.classes, had, abilities: derived?.abilities, loose: t.loose }) }));
      box.replaceChildren(el('p', {}, 'Tap one to see what its first level brings. Nothing changes until you take it.'),
        t.loose ? null : el('p', { class: 'fine muted' }, 'A second class asks for 13 in the main ability of each of your classes. Your DM can lift that in Setup.'),
        el('div', { class: 'pick-cards' }, [...left].sort((a, b) => Boolean(a.why) - Boolean(b.why)).map(({ cls, why }) => el('button', {
          type: 'button', class: 'class-card pick-card', disabled: Boolean(why), 'data-second': cls.id, onClick: () => { look(cls); } },
        t.picture(cls), el('span', { class: 'gallery-name' }, t.marked(cls).name),
        el('span', { class: 'gallery-facts' }, why ? el('span', { class: 'is-locked' }, why) : t.goodAt(cls, 1, true).map(([a, b]) => el('span', {}, el('b', {}, a), ` ${b}`)))))));
    };

    const look = (cls) => {
      const hero = structuredClone(ch);
      hero.classes.push({ class: cls.id, subclass: null, level: 1 });
      let got = { rows: [], features: [] };
      try { got = levelChanges(derived, derive(hero, sources())); } catch { /* it can be taken all the same */ }
      box.replaceChildren(el('h4', { tabindex: '-1' }, `${cls.name} 1, beside ${inWords(had.map((x) => `${classNamed(x.class)} ${x.level}`))}`),
        got.rows.length ? el('div', { class: 'grid stats rises' }, got.rows.map((r) => el('div', { class: 'stat' }, el('div', { class: 'k' }, r.name), el('div', { class: 'v' }, r.to), el('div', { class: 'sub' }, `now ${r.from}`)))) : null,
        el('p', { class: 'fine' }, trainsIn(cls)),
        ...got.features.map((f) => el('details', { class: 'fold' }, el('summary', {}, f.name), el('div', { class: 'feature-text', html: md(f.text || '') }))),
        t.spends ? el('p', { class: 'fine' }, 'This takes a level your DM granted. After that, only your DM can change it.') : null,
        el('div', { class: 'btnrow' },
          el('button', { type: 'button', class: 'act sheet-act', onClick: () => { done(null); t.take(cls.id); } }, `Take ${cls.name} 1`),
          el('button', { type: 'button', class: 'act ghost sheet-act', onClick: () => { list(); box.querySelector(`[data-second="${cls.id}"]`)?.focus(); } }, 'Another class')));
      box.querySelector('h4').focus();
    };

    list();
    return box;
  });
}
