/**
 * The stage on a player's screen: the four places of a fight, and whom the next
 * roll is for.
 *
 * It draws what the phone was sent and holds no rule: the feet and the places are
 * core/arena.js, and only the DM's page moves anybody. Before initiative a phone
 * is sent no place at all, so there is nothing here to hide.
 */

import { el } from '../../core/store.js';
import * as arena from '../../core/arena.js';
import { aimsWith } from '../../core/events.js';

/** Is this fight played on the stage, as far as this screen was told? */
export const onStage = (fight) => arena.isOn(fight) && (fight.combatants || []).some(arena.isPlaced);

/** Who stands in each place, in the order of the fight: [[place, name, rows]], from their back to your back. */
export function placesOf(fight, list = fight.combatants || []) {
  const gap = arena.gapOf(fight);
  return arena.PLACES.map((place) => [place, arena.PLACE_NAMES[place], list.filter((c) => arena.isPlaced(c) && arena.placeOf(c, gap) === place)]);
}

/** "55 feet from you, far", or nothing when either has no place. `about`: side to side is not measured. */
export function feetWords(me, c) {
  if (!me || !c || me.id === c.id || !arena.isPlaced(me) || !arena.isPlaced(c)) return '';
  const ft = arena.feet(me, c);
  const guess = (me.side === 'enemy') === (c.side === 'enemy') || (!(me.on || []).includes(c.id) && Math.abs(me.at - c.at) < 10);
  return `${guess ? 'About ' : ''}${ft} feet from you, ${arena.farWord(ft)}.`;
}

/** Whom they trade blows with: "Close to Borin and Mira." */
export function closeWords(c, list) {
  const names = (c.on || []).map((id) => list.find((x) => x.id === id)?.name).filter(Boolean);
  return names.length ? `Trading blows with ${names.length > 2 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names.join(' and ')}.` : '';
}

/* ---------- the aim ---------- */

let aimed = { fight: null, id: null, foes: [], pick: null };
/** The foe this player tapped, in this fight. It goes out with their next attack, as a hint to the DM's page. */
export function setAim(fightId, id, foes = [], pick = null) { aimed = { fight: fightId || null, id: fightId && id ? id : null, foes: fightId ? foes : [], pick }; }
/** "At whom?" with the foes as buttons, for a roll that is ready and has nobody to go to. Null when it has, and off the stage. */
export function atWhom(then = null) {
  const { fight, id, foes, pick } = aimed;
  if (!fight || id || foes.length < 2 || !pick) return null;
  return el('div', { class: 'f-ways at-whom', role: 'group', 'aria-label': 'At whom?' }, el('strong', {}, 'At whom?'),
    foes.map((c) => el('button', { type: 'button', 'data-keep': `aim:${c.id}`, onClick: () => { pick(c.id); then?.(); } }, c.name)));
}
aimsWith((fightId) => (aimed.fight && aimed.fight === fightId ? aimed.id : null));

/* ---------- a plain strip, for a wide screen ---------- */

/** The four places as lists of names. A press on a name is `onPick(row)`. */
export function strip(fight, { isMine = () => false, aim = null, onPick = null } = {}) {
  if (!onStage(fight)) return null;
  const list = fight.combatants || [];
  return el('div', { class: 'stage-strip', role: 'group', 'aria-label': 'Where everybody stands' }, placesOf(fight).map(([place, name, here]) => el('div', { class: `stage-lane is-${place}` },
    el('h4', {}, name), el('ul', {}, here.map((c) => {
      const foe = c.side === 'enemy';
      const said = [c.name, foe ? 'foe' : '', foe && aim === c.id ? 'aimed at' : '', closeWords(c, list)].filter(Boolean).join(', ');
      return el('li', {}, el('button', { type: 'button', class: `stage-one${foe ? ' is-foe' : ''}${isMine(c) ? ' is-me' : ''}${foe && aim === c.id ? ' is-aim' : ''}${Number(c.hp) <= 0 || c.band === 'down' ? ' is-down' : ''}`,
        'data-keep': `stage:${c.id}`, 'aria-label': said, 'aria-pressed': foe ? String(aim === c.id) : null, onClick: onPick ? () => onPick(c) : null }, c.name));
    })))));
}
