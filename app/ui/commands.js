/**
 * The three commands of a phone and More: what this player does most, in places that
 * never move. The first tap makes one ready and shows what it will do; the button under
 * the thumb then rolls it, and Back spends nothing. More has everything, and is where a
 * player pins their own.
 *
 * core/commands.js says what there is and which three stand here. `does` is the sheet's
 * own hands: { rollAttack, cast, useAction, spend, stand, spells }, so an attack from
 * here is the attack of the Hero screen.
 */

import { el, getState, sign, toast } from '../core/store.js';
import { castWords, loadMaterials } from '../core/casting.js';
import { areaOf, commandsOf, pinAt, threeOf } from '../core/commands.js';
import { saveCharacter } from '../app.js';
import { castHow, castPlan, otherTime, spellNumbers } from '../modes/sheet/cast.js';
import { addedDice, swingTerms } from '../modes/sheet/extras.js';
import { atWhom } from '../modes/fight/stage.js';
import { wouldAsk } from '../modes/sheet/agree.js';
import { reachWord, spellFar, standing, weaponFar } from '../modes/fight/stage.js';
import { arm, armed, takeRollMode } from '../modes/sheet/rollmode.js';
import { forecastPanel, isFree, pips, spellCard, waysRow, workOut } from './forecast.js';
import { art } from './art.js';
import { focusOn, liveSheet, sheetToo, switcher } from './frame.js';
import { icon } from './icons.js';
import { askSheet } from './kit.js';
import { layer } from './layers.js';

let ready = null;            // { hero, key, way: what it is paid with, at, off, place }
let known = false;           // what the spells do in numbers is here
const BOUNCE_MS = 250;       // a thumb that bounces has not said yes

/** Is a command waiting for its roll? */
export const isReady = () => Boolean(ready && ready.hero === getState().characterId);
/** Back: nothing was spent, and what was chosen for this one roll is chosen no more. */
export function unready() { if (!ready) return; ready.off(); ready = null; takeRollMode(); }

/** Read what the spells do in numbers, once. True the first time it is here: what stands on the screen can say more now. */
async function learn(does) {
  if (known) return false;
  const [x] = await Promise.all([spellNumbers(), loadMaterials(), does.learn()]).catch(() => []);
  const news = Boolean(x) && !known;
  if (x) known = true;
  return news;
}

/** What a spell is for, from what it rolls. */
const purpose = (d) => (spell) => {
  const { plan, known } = castPlan(spell, d);
  return !known ? null : plan?.kind === 'healing' ? 'healing' : plan?.dice && plan.kind !== 'temp' ? 'harm' : null;
};

const PICS = { attack: 'combat', spell: 'spell', act: 'now', use: 'now', stance: 'claws', gone: 'die' };
const picOf = (c) => (c.kind === 'spell' && art('schools', String(c.spell.school || '').toLowerCase())) || icon(PICS[c.kind], 22);
const levelOf = (s) => (s.level ? `Level ${s.level}` : 'Cantrip');
/** What a way is, whatever stands before it: the list is made anew with every drawing, and a slot that comes back moves the rest. */
const wayKey = ({ how: h, level }) => JSON.stringify([level, h.slot ? Boolean(h.slot.pact) : null, h.pool || null, Boolean(h.free), Boolean(h.ritual)]);
const placeOf = (c) => (ready?.key === c.key && isReady() ? Math.max(0, c.ways.findIndex((w) => wayKey(w) === ready.way)) : 0);
/** The way that was chosen. One that is gone leaves the first, and no tap that was meant for the other casts it. */
function wayOf(c) {
  const way = c.ways[placeOf(c)];
  if (ready && way && ready.way !== wayKey(way)) {
    if (ready.way !== null) ready.at = performance.now();
    ready.way = wayKey(way);
  }
  return way;
}

/** What stands under its name while it is not ready. */
function under(c, d) {
  if (c.off) return c.off;
  if (c.kind === 'attack') return [`${sign(c.atk.attackBonus)}, ${c.atk.damage}${c.atk.damageBonus ? sign(c.atk.damageBonus) : ''}${addedDice(c.atk, d)}`, reachWord(weaponFar(c.atk))].filter(Boolean).join(', ');
  if (c.kind === 'spell') {
    const [way] = c.ways;
    const reach = areaOf(c.spell) || (c.spell.range || '').replace(' feet', ' ft');
    return [way?.most ? pips(way.left, way.most) : null, way?.most ? ' ' : null, reach || levelOf(c.spell)].filter(Boolean);
  }
  if (c.kind === 'stance') return c.on ? 'You are raging' : `${c.pool?.current ?? 0} left`;
  if (c.pool) return `${c.pool.current} of ${c.pool.max} left`;
  return c.action?.cost ? `${c.action.cost.amount} ${c.action.cost.resource}` : 'Ready';
}

function termsOf(c, d, way) {
  if (c.kind === 'attack') { const { how, place } = swingTerms(c.atk, d); return { atk: c.atk, d, how, place }; }
  const { plan, ask, targets } = castPlan(c.spell, d, way?.level ?? c.spell.level);
  return { plan, ask, targets, d, place: plan?.kind === 'attack' ? standing(spellFar(c.spell)) : null, how: castHow(plan, () => ({ advantage: armed() === 'adv', disadvantage: armed() === 'dis' }), c.spell) };
}
const wordsFor = (c, d) => (w) => { const t = termsOf(c, d, w); return castWords(t.plan, t.targets) || 'as its text says'; };
const warnOf = (c, way, does) => wouldAsk(c.spell, way.how, null, { alone: (level) => does.alone(c.spell.id, level) }).join(' ');

async function run(c, way, does, redraw) {
  const place = ready?.place;
  ready?.off();
  ready = null;
  redraw();
  if (place) focusOn(place);
  // Each says whether it was done: called off or refused, nothing was used.
  let did;
  if (c.kind === 'attack') did = await does.rollAttack(c.atk, getState().derived);
  else if (c.kind === 'spell') did = await does.cast(c.spell, way.how);
  else if (c.kind === 'stance') { did = await does.stand('rage', c.on ? 'calm' : 'raging'); redraw(); }
  else if (c.kind === 'act') did = await does.useAction(c.action);
  else did = await does.spend(c.pool);
  if (did) does.done?.(c);
}

/** Make one ready. `at` is remembered, so that a bounce does not roll it, and `place` is where the focus goes back to. */
function makeReady(c, redraw, place) {
  ready?.off();
  ready = { hero: getState().characterId, key: c.key, way: null, place, at: performance.now(), off: layer(() => { ready = null; takeRollMode(); redraw(); focusOn(place); }) };
  redraw();
  focusOn('ready:go');
}

const isSpell = (c) => c.kind === 'spell';

function card(c, d, does, fight, at, redraw) {
  // An attack roll may have Advantage that only the player knows of.
  const lean = (again) => switcher('How it is rolled', [['', 'Normal'], ['adv', 'Advantage'], ['dis', 'Disadvantage']], armed() || '', (m) => { arm(m || null); again(); });
  return spellCard(c.spell, { lean, other: otherTime(c.spell), ways: c.ways, on: placeOf(c), off: c.off, wordsFor: wordsFor(c, d), warn: (w) => warnOf(c, w, does),
    forWay: (w) => workOut({ kind: 'spell', spell: c.spell, terms: termsOf(c, d, w), fight, at, mode: armed() }),
    cast: (w) => run(c, w, does, redraw) });
}

/** The card of a spell, from a list of them. `ctx` as for commandRows(). */
let opening = false;      // the numbers are a big file: on a slow phone they press again
export async function openSpell(c, { d, does, fight = null, at = null, redraw }) {
  if (opening) return;
  opening = true;
  try { await learn(does); } finally { opening = false; }
  if (!await card(c, d, does, fight, at, redraw)) takeRollMode();
}

/** An attack made ready in a sheet, where there is no scene: the same forecast, what changes it, and one button. */
export function readyAttack(c, { d, does, fight = null, at = null, redraw, extras }) {
  return liveSheet(c.name, (done) => {
    const own = getState().derived || d;
    const atk = own.attacks.find((a) => a.name === c.atk.name) || c.atk;
    const again = () => { sheetToo(); };
    const terms = termsOf({ ...c, atk }, own);
    // The number on the button is the one that is rolled, with what the ticks add or take.
    const toHit = atk.attackBonus + (terms.how.flank?.plus || 0) + (terms.how.ticks?.plus || 0);
    return [forecastPanel(workOut({ kind: 'attack', terms, fight, at, mode: armed() })), atWhom(again),
      switcher('How it is rolled', [['', 'Normal'], ['adv', 'Advantage'], ['dis', 'Disadvantage']], armed() || '', (m) => { arm(m || null); again(); }), extras?.(own, again), does.wordsOf?.(atk, own),
      el('button', { type: 'button', class: 'act f-main sheet-act', onClick: async () => { done(true); await does.rollAttack(atk, own); redraw(); } }, `Roll ${atk.name} ${sign(toHit)}`)];
  }).then((yes) => { if (!yes) takeRollMode(); });
}

/** The command that is ready: { say, act }, the panel and the two buttons. */
function readyRows(c, { d, does, fight, at, foes, redraw, change }) {
  const way = wayOf(c);
  const rolls = c.kind === 'attack' || isSpell(c);
  const one = rolls ? workOut({ kind: c.kind, spell: c.spell, terms: termsOf(c, d, way), fight, at, mode: armed() }) : null;
  const more = [isSpell(c) ? el('button', { type: 'button', class: 'f-link', 'data-keep': 'ready:card',
    // How it is rolled can be changed in there, and that stands here too.
    onClick: () => card(c, d, does, fight, at, redraw).then((cast) => { if (!cast) redraw(); }) }, 'Spell card') : null,
    rolls && (c.kind === 'attack' || one.f.kind === 'attack') ? el('button', { type: 'button', class: 'f-link', 'data-keep': 'ready:change', onClick: change }, 'Change') : null].filter(Boolean);
  const whom = rolls && !at && one.key ? atWhom() : null;
  const aims = rolls && !at && foes > 1 && one.key && !whom ? 'Tap a foe to aim at it.' : '';
  const panel = one ? forecastPanel(one, { more, warn: isSpell(c) && way ? warnOf(c, way, does) : '', note: [aims, one.f.note].filter(Boolean).join(' ') })
    : el('div', { class: 'f-cast' }, el('div', { class: 'f-odds is-text' }, icon(PICS[c.kind], 34)), el('div', { class: 'f-cast-words' }, el('p', {}, el('strong', {}, c.name)),
      el('p', {}, c.kind === 'stance' ? (c.on ? 'It ends, and what it gave ends with it.' : `Spends 1 of the ${c.pool?.current} left. The bonus goes into your Strength attacks.`)
        : c.pool ? `Spends from the ${c.pool.current} left.` : c.action?.text || 'Its text says what it does.')));
  const yes = c.kind === 'spell' ? 'Cast' : c.kind === 'attack' ? 'Roll' : 'Use';
  // With the slots gone a Ritual is still a way.
  const off = way?.how.ritual ? null : c.off;
  const go = el('button', { type: 'button', class: 'f-cmd is-go', 'data-keep': 'ready:go', 'data-press': pressOf(`go:${c.key}:${way ? wayKey(way) : ''}:${armed() || ''}`, { fight, at }), disabled: Boolean(off),
    // A key that is held down goes on pressing, and it is what made this ready.
    onKeydown: (e) => { if (e.repeat && e.key === 'Enter') e.preventDefault(); },
    onClick: () => { if (performance.now() - ready.at > BOUNCE_MS) run(c, way, does, redraw); } },
  el('span', { class: 'f-cmd-pic' }, picOf(c)), el('span', { class: 'f-cmd-words' }, el('strong', {}, `${yes} ${c.name}`), el('small', {}, off || (way?.how.ritual ? 'As a Ritual, no slot' : yes === 'Use' ? 'Tap again to use it' : `Tap again to ${yes.toLowerCase()}${way && isFree(way) ? ', free' : way?.how.pool ? `, ${way.words.split(', ').at(-1)}` : ''}`))));
  const back = el('button', { type: 'button', class: 'f-cmd', 'data-keep': 'ready:back', onClick: () => { const { place } = ready; unready(); redraw(); focusOn(place); } }, el('span', { class: 'f-cmd-words' }, el('strong', {}, 'Back'), el('small', {}, 'nothing is spent')));
  return { say: panel, act: [whom, c.ways.length > 1 ? waysRow(c.ways, c.ways.indexOf(way), wordsFor(c, d), (i) => { ready.way = wayKey(c.ways[i]); redraw(); }) : null, el('div', { class: 'f-cmds is-ready' }, go, back)] };
}

/**
 * What a press on this means, in full, for ui/press.js: a screen drawn anew under
 * the finger gives the press on only when the hero, the fight, the turn and the foe are the same.
 */
const pressOf = (what, { fight, at }) => [getState().characterId, fight?.id, fight?.startedAt, fight?.round, fight?.turn, at?.id, what].map((x) => x ?? '').join('|');

function button(c, i, ctx) {
  const { d, redraw, used } = ctx;
  if (!c) return el('span', { class: 'f-cmd is-empty' }, el('span', { class: 'f-cmd-words' }, el('small', {}, 'Nothing here yet')));
  const spent = !c.off && used?.has(c.time) ? `${{ action: 'Action', bonus: 'Bonus action', reaction: 'Reaction' }[c.time]} used` : '';
  return el('button', { type: 'button', class: `f-cmd${c.off || spent ? ' is-off' : ''}`, 'data-cmd': c.key, 'data-keep': `cmd:${i}`, 'data-press': pressOf(`cmd:${c.key}`, ctx), onClick: () => {
    if (c.kind === 'gone') { toast(`${c.name} is not ready now. Its place is kept: change it under More.`, 'info'); return; }
    makeReady(c, redraw, `cmd:${i}`);
  } }, el('span', { class: 'f-cmd-pic' }, picOf(c)), el('span', { class: 'f-cmd-words' }, el('strong', {}, c.name), el('small', {}, spent || under(c, d))),
  el('span', { class: `f-pin${c.pinned ? ' is-mine' : ''}`, 'aria-hidden': 'true' }, String(i + 1)));
}

/** Everything, and the pins. Resolves with the command that was picked, or null. */
async function openMore({ d, does, redraw }) {
  const all = commandsOf(d, does.spells(d));
  let picking = null;         // the command that looks for a place
  const picked = await askSheet('All you can do', (done) => {
    const box = el('div', { class: 'f-more' });
    const put = async (at, key) => {
      picking = null;
      try { await saveCharacter((c) => { const pins = pinAt(c.pins, at, key); if (pins.length) c.pins = pins; else delete c.pins; return c; }); } catch (err) { if (!err?.told) toast(String(err.message || err), 'bad'); }
      paint();
    };
    const paint = () => {
      const three = threeOf(getState().character?.pins, d, all, purpose(d));
      const slots = el('div', { class: 'f-slots', role: 'group', 'aria-label': 'Your three' }, three.map((c, i) => el('button', { type: 'button', 'data-keep': `slot:${i}`, disabled: !picking && !c?.pinned,
        'aria-label': picking ? `Put ${picking.name} in place ${i + 1}, instead of ${c?.name || 'nothing'}` : `Place ${i + 1}: ${c?.name || 'nothing'}${c?.pinned ? '. Unpin it' : ', filled by the app'}`,
        onClick: () => put(i, picking?.key || null) }, el('span', {}, `${i + 1} ${c?.name || 'Empty'}`), el('small', {}, picking ? 'Put it here' : c?.pinned ? 'Unpin' : 'by itself'))));
      box.replaceChildren(slots, el('p', { class: 'fine' }, picking ? `Where shall ${picking.name} go?` : 'Tap a name to use it. Pin what you use most: it keeps its place.'),
        el('ul', { class: 'f-rows' }, all.map((c) => {
          const at = three.findIndex((x) => x?.pinned && x.key === c.key);
          return el('li', {}, el('div', { class: 'f-row' },
            el('button', { type: 'button', class: 'f-more-name', 'data-cmd': c.key, onClick: () => done(c) }, el('strong', {}, c.name), el('small', {}, [isSpell(c) ? `${levelOf(c.spell)}, ` : '', under(c, d)].flat())),
            el('button', { type: 'button', class: `f-quiet f-more-pin${at >= 0 ? ' is-on' : ''}`, 'data-keep': `pin:${c.key}`, 'aria-pressed': String(at >= 0), 'aria-label': at >= 0 ? `${c.name} is pinned to place ${at + 1}. Unpin it` : `Pin ${c.name}`,
              onClick: () => { if (at >= 0) put(at, null); else { picking = picking?.key === c.key ? null : c; paint(); box.scrollTop = 0; box.closest('.action-sheet').scrollTop = 0; } } },
            at >= 0 ? `Pinned ${at + 1}` : picking?.key === c.key ? 'Which place?' : 'Pin')));
        })));
    };
    paint();
    return box;
  }, 'Back');
  if (picked) makeReady(picked, redraw, 'cmd:more'); else redraw();
}

/**
 * The rows of the Act tab: { say, act }. `say` is null while nothing is ready.
 *   d, does, redraw
 *   fight   the fight as it was sent, with its odds, or null
 *   at      the foe aimed at, { id, name }
 *   foes    how many there are to aim at
 *   used    what is used up this turn, a Set of 'action', 'bonus', 'reaction'
 *   change  opens what changes a roll
 */
export function commandRows(ctx) {
  const { d, does } = ctx;
  if (!known) learn(does).then((news) => { if (news) ctx.redraw(); });
  const all = commandsOf(d, does.spells(d));
  const c = isReady() && all.find((x) => x.key === ready.key);
  if (c) return readyRows(c, ctx);
  if (ready) unready();
  const three = threeOf(ctx.pins, d, all, purpose(d));
  const rest = Math.max(0, all.length - three.filter((x) => x && x.kind !== 'gone').length);
  return { say: null, act: el('div', { class: 'f-cmds act-bar' }, three.map((x, i) => button(x, i, ctx)),
    el('button', { type: 'button', class: 'f-cmd is-more', 'data-keep': 'cmd:more', 'data-press': pressOf('more', ctx), 'aria-haspopup': 'dialog', onClick: () => openMore(ctx) },
      el('span', { class: 'f-cmd-pic', 'aria-hidden': 'true' }, '\u2026'), el('span', { class: 'f-cmd-words' }, el('strong', {}, 'More'), el('small', {}, rest ? `${rest} other${rest === 1 ? '' : 's'}, and pins` : 'Your pins')))) };
}
