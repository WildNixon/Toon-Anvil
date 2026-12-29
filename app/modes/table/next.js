/**
 * When the table plays again: a quiet panel in the Lobby and on the Party
 * screen. A player says for their own hero whether they come, with a word if
 * they like, and the DM reads who. Everybody can save a calendar file, which
 * is made on this device. What it is and how it is kept: core/nextsession.js.
 */

import { el, getState, inTurn, saveFile, toast } from '../../core/store.js';
import { db, notSaved } from '../../core/db.js';
import { log } from '../../core/events.js';
import * as session from '../../core/session.js';
import { ANSWERS, answersTo, icsOf, nextOf, whenWords } from '../../core/nextsession.js';

let said = [];
let sent = [];                 // answers saved here that no read has brought back yet
const wanted = new Map();      // hero and date -> what was pressed last, while it is on its way
const send = inTurn();

/** The answers this seat may read: a player's own, and all of them for the DM. */
export async function readAnswers(campaign) {
  if (!nextOf(campaign)) { said = []; return; }
  if (!session.isOpen() && !session.isDm()) return;
  const rows = await db.queryEvents({ type: 'session_answer', campaignId: campaign.id }).catch(() => null);
  if (!rows) return;
  // One asked for before an answer was saved does not have it.
  sent = sent.filter((ev) => !rows.some((r) => r.id === ev.id));
  said = [...rows, ...sent];
}

function saveDate(next, name) {
  saveFile('next-session.ics', new Blob([icsOf(next, { name })], { type: 'text/calendar' }));
  toast('Saved next-session.ics. Open it to put the date in your calendar.', 'ok');
}

const heroName = (id) => (getState().characters || []).find((c) => c.id === id)?.name || 'A hero';

/** Who said what, for the DM. Nobody is chased: who has not answered is only named. */
export function answersList(next) {
  const all = answersTo(next, said);
  const here = (session.current()?.profiles || []).filter((p) => p.role === 'player').flatMap((p) => p.characterIds || []);
  const silent = here.filter((id) => !all.has(id));
  if (!all.size && !silent.length) return el('p', { class: 'muted fine' }, 'Players answer on their phones while a table is open.');
  return el('ul', { class: 'next-answers' }, [...all].map(([id, a]) => el('li', { 'data-answer': a.answer },
    el('strong', {}, heroName(id)), ` ${ANSWERS[a.answer].toLowerCase()}${a.word ? `: ${a.word}` : ''}`)),
  silent.length ? el('li', { class: 'muted' }, `No answer yet: ${silent.map(heroName).join(', ')}`) : null);
}

function ownAnswer(next, id, redraw, campaign) {
  const now = answersTo(next, said).get(id);
  const word = el('input', { type: 'text', maxlength: '200', value: now?.word || '', placeholder: 'A word to the DM, if you like',
    'aria-label': `A word to the DM for ${heroName(id)}`, 'data-keep': `next:word:${id}` });
  const which = `${next.id}\n${id}`;
  let told = now?.word || '';
  // Every press counts, and the last one is the last the DM is sent.
  const say = (answer) => {
    const text = word.value.trim();
    const mine = { answer };
    told = text;
    wanted.set(which, mine);
    return send(async () => {
      try {
        const ev = await log('session_answer', { nextId: next.id, answer, word: text }, { characterId: id, campaignId: campaign.id });
        sent.push(ev);
        said = [...said, ev];
        word.defaultValue = text;
        if (wanted.get(which) === mine) toast('The DM can read your answer', 'ok');
      } catch (err) { toast(notSaved(err), 'bad'); }
      if (wanted.get(which) !== mine) return;       // the next one draws
      wanted.delete(which);
      redraw();
    }, `${which}\n${answer}\n${text}`);
  };
  // Another word goes with the answer there is. Leaving the field for one of
  // the buttons is no answer yet: that press brings the word along, and a
  // redraw now would take the button from under the finger.
  let pressing = false;
  const tellWord = () => {
    const answer = wanted.get(which)?.answer || now?.answer;
    if (!pressing && answer && word.value.trim() !== told) say(answer);
  };
  word.addEventListener('change', tellWord);
  const many = (session.ownedCharacterIds()?.size || 0) > 1;
  const press = () => {
    pressing = true;
    const over = () => {
      for (const e of ['pointerup', 'pointercancel']) window.removeEventListener(e, over);
      setTimeout(() => { pressing = false; tellWord(); });
    };
    for (const e of ['pointerup', 'pointercancel']) window.addEventListener(e, over);
  };
  return el('div', { class: 'next-own' }, many ? el('strong', {}, heroName(id)) : null,
    el('div', { class: 'btnrow', role: 'group', onPointerdown: press, 'aria-label': many ? `Is ${heroName(id)} coming?` : 'Are you coming?' },
      Object.entries(ANSWERS).map(([answer, label]) => el('button', { type: 'button', class: `act small${now?.answer === answer ? '' : ' ghost'}`,
        'aria-pressed': String(now?.answer === answer), 'data-keep': `next:${answer}:${id}`, onClick: () => say(answer) }, label))), word);
}

/** The same in a line, for a phone: { when, asks }, and `asks` while a hero of this seat has not answered. Null without one. */
export function nextLine(campaign) {
  const next = nextOf(campaign);
  if (!next) return null;
  const own = session.isOpen() && !session.isDm() ? [...session.ownedCharacterIds() || []] : [];
  const all = answersTo(next, said);
  return { when: whenWords(next).when, asks: own.some((id) => !all.has(id)) };
}

/** The panel, or null when there is no next session or it is over. */
export function nextPanel(campaign, redraw) {
  const next = nextOf(campaign);
  if (!next) return null;
  const { when, theirs } = whenWords(next);
  const own = session.isOpen() && !session.isDm() ? [...session.ownedCharacterIds() || []] : [];
  return el('section', { class: 'panel rivets next-session', 'aria-label': 'Next session' }, el('span', { class: 'lvl' }, 'Next session'),
    el('p', { class: 'next-when' }, el('strong', {}, when), next.place ? `, ${next.place}` : ''),
    theirs ? el('p', { class: 'muted fine' }, theirs) : null,
    session.isDm() ? answersList(next) : own.map((id) => ownAnswer(next, id, redraw, campaign)),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', onClick: () => saveDate(next, campaign.name) }, 'Save to my calendar')));
}
