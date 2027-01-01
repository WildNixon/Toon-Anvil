/**
 * What a command will do, on the phone, before the dice fall: the chance and the number
 * it needs, the damage from the least to the most, and what stands in its way. And the
 * spell card, with the facts of a spell and what each slot changes.
 *
 * The sums are core/forecast.js, which starts from what the roll starts from. What the
 * DM lets a table see of a foe comes ready made with the fight (core/foeodds.js): nothing
 * here works out a foe's Armor Class, and where the DM shows nothing there is nothing.
 */

import { conditionLinks } from './spell-links.js';
import { el, inWords, md, sign } from '../core/store.js';
import { areaOf } from '../core/commands.js';
import { needsFocus } from '../core/casting.js';
import { ABILITY_NAMES } from '../core/fight.js';
import { behindCover, blowKey, forecastAttack, forecastSpell, oddsSay, leanOf, saveKey } from '../core/forecast.js';
import { answerTo } from '../core/foeodds.js';
import { tiltWords } from '../core/tilts.js';
import { askSheet } from './kit.js';

const NAMES = { none: 'played from its text' };
const n = (x) => String(Math.round(x));
/** "8 to 48", or "10" when it is always that. */
export const spanOf = (x) => (x.min === x.max ? n(x.min) : `${n(x.min)} to ${n(x.max)}`);
const typesOf = (parts) => inWords([...new Set(parts.map((p) => p.type).filter(Boolean))]);

/** "8 to 48 fire, about 28" with the words around it. */
export function damageWords(f) {
  if (!f.damage) return '';
  const what = typesOf(f.parts);
  const span = `${spanOf(f.damage)}${what ? ` ${what}` : ''}`;
  const about = f.damage.min === f.damage.max ? '' : `, about ${n(f.damage.mean)}`;
  if (f.kind === 'healing') return `Heals ${spanOf(f.damage)}${about}`;
  if (f.kind === 'temp') return `${spanOf(f.damage)} temporary hit points`;
  return `${f.kind === 'attack' && f.times > 1 ? `${f.times} times ` : ''}${span}${about}${f.save ? (f.half ? ', half on a save' : ', none on a save') : ''}`;
}

/**
 * One command worked out as everything stands now.
 *   { f, big, small, need, why, bad, damage, crit, leans }
 * `terms` is { atk, d, how } for an attack and { plan, ask, d, how } for a spell. `at` is
 * the foe aimed at, { id, name }, or null.
 */
export function workOut({ kind, terms, spell = null, fight, at, mode }) {
  const { d } = terms;
  const f = kind === 'attack' ? forecastAttack(terms.atk, d, terms.how) : forecastSpell(terms.plan, d, terms.how);
  const save = f.save ? f : f.then?.save ? f.then : terms.ask;
  // Half Cover is 2 more to its Armor Class, which is 2 less on the roll: the DM's page answers for both.
  const half = f.kind === 'attack' && terms.place?.half;
  const key = f.kind === 'attack' ? blowKey(half ? behindCover(f.toHit) : f.toHit) : save ? saveKey(save.save, save.dc) : null;
  const odds = at && key ? answerTo(fight?.odds, at.id, key, spell?.id) : null;
  const said = oddsSay(odds);
  const lean = f.kind === 'attack' ? leanOf(f.toHit) : 0;
  const tilt = kind === 'attack' ? terms.atk.tilt : terms.plan?.tilt;
  const armed = mode === 'adv' ? 'you chose Advantage' : mode === 'dis' ? 'you chose Disadvantage' : '';
  const why = f.kind === 'attack' ? [lean > 0 ? 'Advantage' : lean < 0 ? 'Disadvantage' : '', [...tiltWords(tilt), armed, terms.how.flank ? 'flanking' : '', ...(terms.how.ticks?.said || []), terms.how.stood].filter(Boolean).join(', ')].filter(Boolean).join(': ') : '';
  const added = (f.toHit?.dice || []).map((x) => `${x.less ? '-' : '+'}${x.dice} ${x.from}`).join(', ');
  const base = { f, need: odds?.need || null, lean, why: [why, half ? 'Half cover, +2 to its AC' : '', terms.place?.short ? `${terms.place.short} feet short` : '', added].filter(Boolean).join('. '), bad: lean < 0,
    damage: damageWords(f), crit: f.crit ? `Critical: ${spanOf(f.crit)}` : '', key, save };
  if (f.kind === 'attack') {
    return { ...base, big: said?.big || `${sign(f.toHit.mod)}`, small: said ? `to hit ${at.name}` : 'to hit' };
  }
  if (save) {
    return { ...base, big: said?.big || `DC ${save.dc}`, small: said ? `${at.name} fails its ${ABILITY_NAMES[save.save]} save` : `${ABILITY_NAMES[save.save]} save` };
  }
  if (f.damage) return { ...base, big: n(f.damage.mean), small: f.kind === 'healing' ? 'hit points, about' : f.kind === 'temp' ? 'temporary' : 'damage, never misses', damage: base.damage };
  return { ...base, big: '', small: NAMES.none };
}

/** The panel over the two buttons. `more` are its own buttons, `warn` is what will be asked before it is cast. */
export function forecastPanel(one, { note = '', warn = '', more = [] } = {}) {
  return el('div', { class: 'f-cast', role: 'status', 'aria-label': 'What it will do' },
    el('div', { class: `f-odds${one.big ? '' : ' is-text'}` }, one.big ? el('strong', {}, one.big) : null, el('span', {}, one.small)),
    el('div', { class: 'f-cast-words' },
      one.need || one.why ? el('p', { class: one.bad ? 'is-bad' : '' }, one.need ? el('b', { class: 'f-need' }, `${one.need}+`) : null,
        one.need ? (one.lean < 0 ? ' on both dice. ' : one.lean > 0 ? ' on either die. ' : ' on the die. ') : null, one.why) : null,
      one.damage ? el('p', {}, el('strong', {}, one.damage), one.crit ? el('small', {}, ` ${one.crit}`) : null) : null,
      warn ? el('p', { class: 'is-bad' }, warn) : null,
      note ? el('p', {}, note) : null),
    more.length ? el('div', { class: 'f-cast-more' }, more) : null);
}

/** "3 of 4 left" as stones, with the words for whoever hears them. */
export const pips = (left, most) => (most > 0 ? el('span', { class: 'f-pips' }, el('span', { 'aria-hidden': 'true' }, `${'\u25cf'.repeat(Math.min(9, left))}${'\u25cb'.repeat(Math.max(0, Math.min(9, most) - left))}`),
  el('span', { class: 'vh' }, `${left} of ${most} left`)) : null);

/** The slots a spell can be cast from, and what each of them makes of it. */
export function waysRow(ways, on, wordsFor, pick) {
  const row = el('div', { class: 'f-ways', role: 'group', 'aria-label': 'Which slot' }, ways.map((w, i) => el('button', { type: 'button', 'aria-pressed': String(i === on), 'data-keep': `way:${i}`, onClick: () => pick(i) },
    el('strong', {}, w.words, ' ', w.most ? pips(w.left, w.most) : null), el('small', {}, wordsFor(w)))));
  // Nine of them are a line that is pushed sideways: the one that is on is in sight.
  queueMicrotask(() => { const at = row.children[on]; if (at) row.scrollLeft = at.offsetLeft - row.offsetLeft - (row.clientWidth - at.offsetWidth) / 2; });
  return row;
}

const fact = (k, v) => el('div', {}, el('dt', {}, k), el('dd', {}, v));
const ORDER = ['', '1st', '2nd', '3rd'];
const levelWords = (s) => (s.level ? `${ORDER[s.level] || `${s.level}th`} level` : 'Cantrip');

/** What casting it asks for, in words: "Words, a gesture, and a pinch of sand". */
export function castNeeds(s) {
  const asks = String(s.components || '').replace(/\(.*/s, '');
  const has = (x) => new RegExp(`(^|[^A-Za-z])${x}([^A-Za-z]|$)`).test(asks);
  const thing = s.material || /\((.*)\)/s.exec(String(s.components || ''))?.[1];
  const said = [has('V') && 'spoken words', has('S') && 'a gesture with a free hand', has('M') && (thing ? `this: ${thing}` : 'a material, which is not named')].filter(Boolean);
  const words = said.join(', ');
  return words ? words[0].toUpperCase() + words.slice(1) : 'Not written down for this spell';
}

/** The facts of a spell, and under them what casting it asks for. */
export const spellFacts = (s) => el('dl', { class: 'f-facts' },
  fact('Level', `${levelWords(s)}, ${String(s.school || '').toLowerCase()}`), fact('Takes', String(s.castingTime || '').split(',')[0] || 'Not said'), fact('Range', s.range || 'Not said'),
  fact('Area', areaOf(s) || 'One target or its text'), fact('Lasts', String(s.duration || '').replace(/^Concentration, /i, '') || 'Not said'),
  fact('Concentration', s.concentration ? 'Yes' : needsFocus(s) ? 'While you cast it' : 'No'),
  el('div', { class: 'f-needs' }, el('dt', {}, 'Casting needs'), el('dd', {}, castNeeds(s))));

/** Does this way cost no slot and no points? */
export const isFree = ({ how, words }) => Boolean(how.free) || (Boolean(how.pool) && words === 'Free');
/** What the button of the card says: how it is cast, and what it costs where that is no slot. */
const castWay = (way) => (way.how.ritual ? 'Cast it as a Ritual' : isFree(way) ? 'Cast free'
  : !way.level ? 'Cast it' : way.how.pool ? `Cast at ${way.words.replace('Level', 'level')}` : `Cast at level ${way.level}`);

/**
 * The spell card. `forWay(way)` works one way out (workOut), `cast(way)` casts it,
 * and `off` is why there is no way to.
 * `lean(again)` is the switch for Advantage, for a spell that rolls to hit, and `other` what
 * a second casting time asks for. Resolves when it is shut, with true when it was cast.
 */
export function spellCard(spell, { ways, on = 0, off = null, forWay, wordsFor, warn, cast, lean = null, other = null }) {
  let at = Math.min(on, Math.max(0, ways.length - 1));
  return askSheet(spell.name, (done) => {
    const box = el('div', { class: 'f-card' });
    const paint = () => {
      const way = ways[at];
      const one = forWay(way || { level: spell.level });
      const asks = way ? warn(way) : '';
      box.replaceChildren(...[spellFacts(spell), conditionLinks(spell),
        one.save ? el('p', { class: 'f-card-line' }, el('span', {}, `${ABILITY_NAMES[one.save.save]} save`), el('strong', {}, String(one.save.dc))) : null,
        one.f.kind === 'attack' ? el('p', { class: 'f-card-line' }, el('span', {}, 'To hit'), el('strong', {}, sign(one.f.toHit.mod))) : null,
        one.f.kind === 'attack' && one.why ? el('p', { class: 'fine' }, one.why) : null,
        one.f.kind === 'attack' && lean ? lean(paint) : null,
        one.damage ? el('p', { class: 'f-card-line' }, el('span', {}, one.f.kind === 'healing' ? 'Heals' : 'Damage'), el('strong', {}, one.damage.replace(/^Heals /, ''))) : null,
        ways.length > 1 || way?.how.ritual ? waysRow(ways, at, wordsFor, (i) => { at = i; paint(); }) : null,
        asks ? el('p', { class: 'f-now' }, el('strong', {}, 'Right now: '), asks) : null,
        way ? el('button', { type: 'button', class: 'act f-main sheet-act', onClick: () => { done(true); cast(way); } }, castWay(way))
          : el('p', { class: 'f-now' }, off && off !== 'No slot left' ? `${off}.` : 'There is no slot left for it.'),
        el('details', { class: 'fold' }, el('summary', {}, 'The whole text'),
          /,/.test(spell.castingTime || '') ? el('p', { class: 'fine' }, spell.castingTime) : null, other ? el('p', { class: 'fine' }, other) : null, el('div', { html: md(spell.text || 'No text came with this spell.') }),
          spell.material ? el('p', { class: 'fine' }, `Materials: ${spell.material}`) : null,
          spell.higherLevel ? el('div', { html: md(`_At higher levels:_ ${spell.higherLevel}`) }) : null)].filter(Boolean));
    };
    paint();
    return box;
  }, 'Back');
}
