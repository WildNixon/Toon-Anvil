/**
 * A fight that runs, on the DM's one screen: the turn order in one row over
 * the list, and under it the bar of the fighter that is picked, with their
 * numbers, the six actions (row-menu.js) and what they can do.
 *
 * The list between them is the Stage's own (runner.js). The bar stands still
 * at the foot of the window while the list goes by, on a narrow one too. What a foe can do stands in
 * the bar and nowhere else here: a button that is there twice is pressed twice.
 */

import { el, keepsPlace, selfPainting, toast } from '../../core/store.js';
import * as desk from './fightdesk.js';
import { attacks, fighter, heroOf, numbers, slotsLeft, tellFacts } from './fighter.js';
import { at, inSight, pick, pickedId, tellBar } from './picked.js';
import { ACTS, act, readMore } from './row-menu.js';
import { fits } from './desk-fit.js';
import { ruleNames } from './pointing.js';
import { state } from './runner.js';

let turnSeen = '';
let turnShown = '';          // the turn whose row was brought into sight

/** The list scrolls in itself on a tab that fits, so whoever is up is brought into sight there: once for each turn, and after it stands on the page. */
function showTurn(turn) {
  if (turn === turnShown) return;
  requestAnimationFrame(() => {
    const id = state.combatants[state.turn]?.id;
    const list = document.querySelector('.fit-col > .has-bar');
    const row = id && list && at(list, 'more', id)?.closest('.combatant');
    if (!row) return;
    turnShown = turn;
    inSight(list, row);
  });
}

/** The order from left to right, wherever it began: who is up is marked, and who is down says so. */
function strip() {
  const list = el('ol', { class: 'turn-order', 'aria-label': 'Turn order' }, state.combatants.map((c, i) => {
    const down = c.hp <= 0;
    return el('li', { 'aria-current': i === state.turn ? 'true' : null },
      el('button', { type: 'button', class: `turn-one${c.side === 'enemy' ? ' is-foe' : ''}${down ? ' is-down' : ''}`, 'data-who': c.id, 'data-keep': `turn:${c.id}`, 'aria-haspopup': 'menu' },
        el('span', { class: 'turn-name' }, c.name), el('small', {}, down ? 'down' : `${c.hp}/${c.hpMax}`)));
  }));
  // Whoever is up is in sight in a fight that is longer than the row.
  requestAnimationFrame(() => {
    const up = list.querySelector('[aria-current]');
    if (up) list.scrollLeft = up.offsetLeft - list.clientWidth / 3;
  });
  return list;
}

function bar(S) {
  const paint = () => {
    const c = fighter(pickedId()) || state.combatants[state.turn];
    host.dataset.about = c?.id || '';
    if (!c) return [];
    host.setAttribute('aria-label', `${c.name}, the fighter that is picked`);
    const { says, has } = numbers(c);
    const more = readMore(c);
    const notSaved = (err) => { toast(String(err.message || err), 'bad'); S.redraw(); };
    const can = c.kind === 'pc' ? null : desk.actsRow(c, { monsters: S.ctx.monsters, redraw: S.redraw, notSaved });
    const d = heroOf(c);
    const lines = d ? [attacks(c).join(' \u00b7 '), slotsLeft(d)].filter(Boolean) : [];
    return [el('div', { class: 'bar-who' }, el('strong', {}, `${c.name}${c.hp <= 0 ? ' (down)' : ''}`), el('span', {}, says.join(' \u00b7 ')),
      has.length ? el('span', { class: 'bar-has' }, has.flatMap((t, i) => [i ? ' \u00b7 ' : '', ...(i ? [t] : ruleNames(t))])) : null, c.dmNote ? el('span', { class: 'who-note' }, `Your note: ${c.dmNote}`) : null),
    el('div', { class: 'bar-acts', role: 'group', 'aria-label': `For ${c.name}`, 'data-press': `bar|${state.fightId}|${c.id}` },
      ACTS.map(({ id, key, label, says: title }) => el('button', { type: 'button', class: 'act ghost small', title, 'aria-keyshortcuts': key, 'data-keep': `bar:${id}`,
        'aria-pressed': id === 'reaction' ? String(Boolean(c.reacted)) : null, onClick: (e) => act(e.currentTarget.closest('.desk'), id, c.id) }, label, ' ', el('kbd', { 'aria-hidden': 'true' }, key))),
      el('button', { type: 'button', class: 'act ghost small', title: 'Any dice, and what they roll. Only you see it', 'aria-keyshortcuts': 'Q', 'data-keep': 'bar:dice', onClick: () => desk.dice(c, S.ctx.monsters) }, 'Dice', ' ', el('kbd', { 'aria-hidden': 'true' }, 'Q')),
      more ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'bar:read', onClick: more.run }, more.label) : null),
    can || (lines.length ? el('div', { class: 'bar-can' }, lines.map((t) => el('p', {}, t))) : null)];
  };
  let host = { dataset: {}, setAttribute() {} };
  host = selfPainting('data-fight-bar', paint, { class: 'fight-bar', role: 'region' });
  host.paint();
  // Its height changes with who is picked and what is open in it, and Tab goes through the rows without us.
  new ResizeObserver(() => tellBar(host.parentElement)).observe(host);
  return host;
}

/** The desk a row is drawn with here: names that open the menu, and what they can do left to the bar. */
export const deskHere = () => ({ ...desk, menu: true, row: (c, ctx) => desk.row(c, { ...ctx, barred: state.started }) });

/** Put the row and the bar into the panel of the fight. */
export function dress(panel, S) {
  tellFacts({ monsters: S.ctx.monsters, heroes: S.heroes });
  // The next turn is about the next one, whoever was picked before.
  const turn = `${state.fightId}:${state.started}:${state.round}:${state.combatants[state.turn]?.id}`;
  if (turn !== turnSeen) { if (turnSeen) pick(null); turnSeen = turn; }
  const order = panel.querySelector('.order');
  if (!state.started || !order) return panel;
  panel.classList.add('has-bar');
  panel.querySelector('.lvl').after(strip());
  order.after(bar(S));
  // On a tab that fits every line counts: the save to call for stands with the turn.
  const call = panel.querySelector(':scope > .call-start');
  if (fits(S)) { keepsPlace(`fight:${state.fightId}`, order); showTurn(turn); }        // the list scrolls in itself there
  if (fits(S) && call) panel.querySelector('.fight-head > .btnrow').append(call);
  return panel;
}
