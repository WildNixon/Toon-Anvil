/**
 * What a casting asks first, and the paying for it: for a spell cast from the
 * sheet (cast.js) and for a Divine Smite on an attack (extras.js).
 *
 * core/casting.js holds every rule. castNow() says what there is to ask, and
 * works out the hero after the casting. This file shows the questions, all of
 * them in one sheet, and hands back the yes. Until there is a yes to each,
 * nothing is saved, rolled or written.
 *
 * The questions are asked of the hero in hand, and again of the hero as they
 * are when the save's turn comes. If another device changed them meanwhile
 * there may be one that nobody agreed to: nothing is paid, and it is asked.
 */

import { el, getState, toast } from '../../core/store.js';
import { getContext } from '../../core/events.js';
import { castNow, questionWords, tookBy } from '../../core/casting.js';
import { turnKeyOf } from '../../core/fight.js';
import { heldNow, owe } from '../../core/owed.js';
import * as session from '../../core/session.js';
import { liveRecord } from '../../ui/components/liveside.js';
import { askSheet } from '../../ui/kit.js';
import { saveWorked } from '../../app.js';

const atTable = () => session.isOpen() && !session.isDm();

/** The fight's own mark for the turn it is, as this phone last heard it, or null. */
export const turnNow = () => (atTable() ? turnKeyOf(liveRecord()) : null);

/** Is a fight running that a save could be asked in? */
export const fightRuns = () => Boolean(atTable() ? turnNow() : getContext().fightId);

/** Why it could not be paid for, as the player reads it. */
const refusal = ({ reason, say }, spell, how) => ({
  pool: say,
  gear: say,
  ritual: `${spell.name} is a Ritual only while you have it prepared`,
  'no slot': how.slot ? 'That slot is spent already' : 'No slot high enough is left',
}[reason] || `${spell.name} cannot be cast now`);

/** What the button says that casts it all the same. */
function yesWords(questions, spell) {
  const held = questions.find((q) => q.kind === 'concentration');
  const against = questions.some((q) => q.kind === 'slot' || q.kind === 'gear' || q.state === 'missing');
  if (held?.on === spell.name) return against ? 'Cast it anyway, and let the first one go' : 'Cast it, and let the first one go';
  if (held) return `Cast it${against ? ' anyway' : ''}, and let ${held.on} go`;
  return against ? 'Cast anyway' : 'Cast it';
}

/** The one sheet. Resolves 'yes', 'have' (and never ask for this one again), or null. */
function askAll(questions, spell, again) {
  // A thing that is only shown, and that the pack does not know of.
  const shown = questions.some((q) => q.kind === 'gear' || (q.kind === 'material' && q.state === 'missing' && !q.part?.used));
  return askSheet(`Cast ${spell.name}?`, (done) => {
    const button = (words, answer, look = '') => el('button', { type: 'button', class: `act ${look}sheet-act`,
      onClick: () => done(answer) }, words);
    return [
      again ? el('p', { class: 'fine' }, 'Something changed while you were asked, and nothing is cast yet.') : null,
      el('ul', { class: 'cast-asks' }, questions.map((q) => el('li', {}, questionWords(q, spell)))),
      button(yesWords(questions, spell), 'yes'),
      shown ? button(questions.length > 1 ? 'I have it: do not ask again, and cast it' : 'I have it: do not ask again', 'have', 'ghost ') : null,
    ].filter(Boolean);
  }, 'Not now');
}

/** Adds the yes to `yes`. False for "Not now". */
async function askMore(yes, questions, spell, again) {
  const answer = await askAll(questions, spell, again);
  if (!answer) return false;
  yes.agreed.push(...questions.map((q) => q.key));
  yes.remember ||= answer === 'have';
  return true;
}

/** What nobody has said yes to. */
const open = (out, yes) => (out.reason === 'ask' ? out.questions.filter((q) => !yes.agreed.includes(q.key)) : []);

/**
 * Ask what there is to ask, of the hero in hand. Saves nothing. Resolves the
 * yes that payCast() takes, or null for "Not now". `alone` is castNow()'s.
 */
export async function askFirst(spell, how, mech, { alone = null } = {}) {
  const yes = { agreed: [], remember: false };
  if (paidAlready(spell)) return yes;
  const { character, derived } = getState();
  const out = castNow(structuredClone(character), derived, spell, how, { mech, turn: turnNow(), agreed: [], remember: false, alone });
  const asks = open(out, yes);
  return !asks.length || await askMore(yes, asks, spell, false) ? yes : null;
}

/* A save can land and its answer be lost, and the look that follows it too.
 * The player is told that it was not saved, and presses again. So what the last
 * try would have left is kept, and a hero who stands just so has paid. Only
 * for a minute from being told so, and not once the player has changed the slots by hand: after
 * that a hero can stand just so with nothing paid. */
const PAID = ['slotState', 'pactUsed', 'resourceState', 'slotTurn', 'concentration', 'inventory', 'hasMaterials', 'castPass', 'readied'];
const paidParts = (hero) => JSON.stringify([PAID.map((k) => hero[k] ?? null), (hero.toGive || []).map((x) => x.act)]);
const SURE_AFTER = 60000;
let unsure = null;      // { hero, spell, left, got, at }
const landed = (hero, spell) => unsure?.hero === hero.id && Date.now() - unsure.at < SURE_AFTER
  && unsure.spell === spell.name && unsure.left === paidParts(hero);

/** Slots or points were changed by hand: what a lost try would have left says nothing any more. */
export function forgetTry() { unsure = null; }

/** Did the last try at this spell pay after all? Then its answer: there is nothing more to choose or to ask. */
export const paidAlready = (spell) => (landed(getState().character, spell) ? unsure.got : null);

const put = (c, next) => {
  for (const k of Object.keys(c)) if (!(k in next)) delete c[k];
  Object.assign(c, next);
};

/**
 * Pay for a casting that was agreed to. Resolves castNow()'s answer with `was`,
 * the sheet as it was before the casting, or null: refused, which has been
 * said, or called off.
 *
 * `owes(level)` answers { act, name } for a spell that somebody is to get. It
 * is written down in the same save as owed, with all it took, and what it
 * replaces only waits to end until somebody has it: see owed.js.
 */
export async function payCast(spell, how, mech, yes, { alone = null, owes = null } = {}) {
  for (;;) {
    let got = null;
    let asks = [];
    let sure = null;
    // eslint-disable-next-line no-await-in-loop
    const saved = await saveWorked((c, d) => {
      // Runs again when somebody else got there first: only the last run counts.
      got = null;
      asks = [];
      if (landed(c, spell)) { got = unsure.got; return; }
      const before = paidParts(c);
      const out = castNow(c, d, spell, how, { mech, turn: turnNow(), agreed: yes.agreed, remember: yes.remember, alone });
      asks = open(out, yes);
      if (asks.length) return;          // the hero as they were: nothing is saved
      if (!out.ok) throw new Error(refusal(out, spell, how));
      const one = owes?.(out.level);
      if (one) {
        const { concentration, concentrationId: held } = out.hero;
        const holds = Boolean(concentration) && held !== c.concentrationId;
        out.hero = owe(out.hero, { ...one, spell: spell.id, level: out.level, took: tookBy(c, out, how, d),
          ...(holds ? { was: heldNow(c), held } : {}) });
        if (holds) out.events = [];
      }
      got = { ...out, was: d, owed: one?.act || null };
      const left = paidParts(out.hero);
      sure = left === before ? null : { hero: c.id, spell: spell.name, left, got };
      put(c, out.hero);
    });
    if (!saved) { if (sure) unsure = { ...sure, at: Date.now() }; return null; }
    if (got) {
      if (unsure?.got === got) toast(`${spell.name} was paid for the first time you pressed`, 'info');
      unsure = null;
      return got;
    }
    // eslint-disable-next-line no-await-in-loop
    if (!await askMore(yes, asks, spell, true)) return null;
  }
}

/** What would be asked if it were cast now, as words, for a forecast. Nothing is saved. */
export function wouldAsk(spell, how, mech, { alone = null } = {}) {
  const { character, derived } = getState();
  const out = castNow(structuredClone(character), derived, spell, how, { mech, turn: turnNow(), agreed: [], remember: false, alone });
  return (out.questions || []).map((q) => questionWords(q, spell));
}
