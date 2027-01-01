/**
 * The stage on a player's screen: the four places of a fight, and whom the next
 * roll is for.
 *
 * It draws what the phone was sent and holds no rule: the feet and the places are
 * core/arena.js, and only the DM's page moves anybody. What the places do to the
 * player's own roll is worked out here (standing): the long range, a foe on them, a
 * foe that is down. They can take it off, and nothing is ever refused. Before initiative a phone
 * is sent no place at all, so there is nothing here to hide.
 */

import { el, getState } from '../../core/store.js';
import { attacksAgainst, conditionRules } from '../../core/conditions.js';
import * as arena from '../../core/arena.js';
import { aimsWith } from '../../core/events.js';
import { liveRecord } from '../../ui/components/liveside.js';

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

let aimed = { fight: null, id: null, hero: null, foes: [], pick: null };
let off = null;          // the fight and foe where the player said that the place changes nothing
const spot = () => `${aimed.fight}|${aimed.id}`;
/** The foe this player tapped, in this fight. It goes out with their next attack, as a hint to the DM's page. With no fight there is no aim. */
export function setAim(fight, id, foes = [], pick = null) { aimed = { fight: fight?.fightId || null, id: fight?.fightId && id ? id : null, hero: getState().characterId, foes: fight?.fightId ? foes : [], pick }; }
/** The fight as it is now, when the aim is still one in it and of the hero in hand. A roll from any other page asks it too. */
function aimedIn() {
  const fight = liveRecord();
  return aimed.id && aimed.hero === getState().characterId && fight?.started && fight.fightId === aimed.fight && onStage(fight) ? fight : null;
}
// Off the stage nobody stands anywhere, and still the DM's page knows whom the roll is for.
aimsWith((fightId) => (aimed.fight === fightId && aimed.id && aimed.hero === getState().characterId && liveRecord()?.fightId === fightId ? aimed.id : null));

/** "At whom?" with the foes as buttons, for a roll that is ready and has nobody to go to. Null when it has, and off the stage. */
export function atWhom(then = null) {
  const { fight, id, foes, pick } = aimed;
  if (!fight || id || foes.length < 2 || !pick || !onStage(liveRecord())) return null;
  return el('div', { class: 'f-ways at-whom', role: 'group', 'aria-label': 'At whom?' }, el('strong', {}, 'At whom?'),
    foes.map((c) => el('button', { type: 'button', 'data-keep': `aim:${c.id}`, onClick: () => { pick(c.id); then?.(); } }, c.name)));
}

const canHinder = (c) => !conditionRules(c.conditions || []).idle.length && !(c.conditions || []).includes('Blinded');
/** What a weapon reaches, and a spell by its range. Null for one with nothing to measure. */
export const weaponFar = (atk) => ({ far: arena.weaponReach(atk), what: atk.name || '' });
export const spellFar = (spell) => ({ far: arena.spellReach(spell), what: null });

/**
 * How the hero in hand stands to the foe they aim at, for one attack: aimAt() of
 * core/arena.js with { up, down }, what it does to the roll in words. Null with
 * no aim, or off the stage. `it` is weaponFar() or spellFar().
 */
export function standing(it) {
  const { characterId, derived: d } = getState();
  const fight = aimedIn();
  const rows = fight?.combatants || [];
  const me = rows.find((c) => c.kind === 'pc' && c.characterId === characterId);
  const foe = me && rows.find((c) => c.id === aimed.id);
  if (!foe || !it?.far || !d) return null;
  const speed = d.speeds?.walk;
  const left = Number.isFinite(speed) ? Math.max(0, arena.speedNow(speed, { rough: fight.arena.rough === true }) - (me.walked || 0)) : Infinity;
  // A swing in somebody else's turn is a Reaction: the foe was beside them, wherever it has gone since.
  const passing = it.what !== null && it.far.reach && !it.far.ranged && rows[fight.turn]?.id !== me.id;
  const at = passing ? { way: 'melee', passing, walked: 0, short: 0, far: false, held: false, half: false, near: true } : arena.aimAt(rows, me.id, foe.id, it.far, left, canHinder);
  if (!at) return null;
  const spared = arena.sparedBy((d.features || []).map((f) => f.text), it.what);
  const now = { ...at, far: at.far && !spared.long, held: at.held && !spared.close, half: at.half && !spared.cover };
  const way = attacksAgainst(foe.conditions || [])[now.near ? 'near' : 'far'];
  const conds = `${foe.name} is ${(foe.conditions || []).join(' and ')}`;
  return { ...now, foe, up: way === 'advantage' ? [conds] : [], down: [now.far && 'long range', now.held && 'a foe is on you', way === 'disadvantage' && conds].filter(Boolean) };
}
/** What the place does to this roll: { advantage, disadvantage, words }, or null. Nothing when the player took it off. */
export function edgeOf(it) {
  const at = off === spot() ? null : standing(it);
  return at && (at.up.length || at.down.length) ? { advantage: at.up.length > 0, disadvantage: at.down.length > 0, words: [...at.up, ...at.down].join(', ') } : null;
}
/** Does the place count for this foe, and is there one to count? For the box that takes it off. */
export const counts = () => (aimedIn() ? { on: off !== spot(), flip: (on) => { off = on ? null : spot(); } } : null);

/** One small word for the button of an attack, or ''. */
export function reachWord(it) {
  const at = standing(it);
  if (!at) return '';
  if (at.passing) return '';
  return at.short ? `${at.short} feet short` : off !== spot() && at.down.length && !at.up.length ? 'Disadvantage' : at.walked ? `${at.way === 'melee' ? 'walk' : 'step up'} ${at.walked} feet` : 'reaches';
}

/** What stands between the two of them, for the line of a foe: cover, and a foe that is on the hero. */
export function betweenWords(me, c, list) {
  if (!me || !c || c.side !== 'enemy' || me.side === 'enemy') return '';
  const held = (me.on || []).some((id) => { const x = list.find((y) => y.id === id); return x && !arena.isFallen(x) && canHinder(x); });
  return [arena.halfCover(list, me, c) ? 'Half cover from here, +2 to its AC: a friend of its is in the way.' : '', held ? 'A foe is on you: Disadvantage on ranged attacks.' : ''].filter(Boolean).join(' ');
}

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
