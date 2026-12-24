/**
 * When the table plays again: a quiet panel in the Lobby and on the Party
 * screen. A player says for their own hero whether they come, with a word if
 * they like, and the DM reads who. Everybody can save a calendar file, which
 * is made on this device. What it is and how it is kept: core/nextsession.js.
 */

import { el, getState, toast } from '../../core/store.js';
import { db, notSaved } from '../../core/db.js';
import { log } from '../../core/events.js';
import * as session from '../../core/session.js';
import { ANSWERS, answersTo, icsOf, nextOf, whenWords } from '../../core/nextsession.js';

let said = [];
let busy = false;

/** The answers this seat may read: a player's own, and all of them for the DM. */
export async function readAnswers(campaign) {
  if (!nextOf(campaign) || !session.isOpen()) { if (!campaign?.nextSession) said = []; else await readAlone(campaign); return; }
  said = await db.queryEvents({ type: 'session_answer', campaignId: campaign.id }).catch(() => said);
}
/** With no table open the DM still reads who comes. */
async function readAlone(campaign) {
  if (session.isDm()) said = await db.queryEvents({ type: 'session_answer', campaignId: campaign.id }).catch(() => said);
}

function saveFile(next, name) {
  const file = new Blob([icsOf(next, { name })], { type: 'text/calendar' });
  const a = el('a', { href: URL.createObjectURL(file), download: 'next-session.ics' });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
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
  const send = async (answer) => {
    if (busy) return;
    busy = true;
    const text = word.value.trim();
    try {
      const ev = await log('session_answer', { nextId: next.id, answer, word: text }, { characterId: id, campaignId: campaign.id });
      said = [...said, ev];
      word.defaultValue = text;
      toast('The DM can read your answer', 'ok');
    } catch (err) { toast(notSaved(err), 'bad'); }
    busy = false;
    redraw();
  };
  word.addEventListener('change', () => { if (now && word.value.trim() !== now.word) send(now.answer); });
  const many = (session.ownedCharacterIds()?.size || 0) > 1;
  return el('div', { class: 'next-own' }, many ? el('strong', {}, heroName(id)) : null,
    el('div', { class: 'btnrow', role: 'group', 'aria-label': many ? `Is ${heroName(id)} coming?` : 'Are you coming?' },
      Object.entries(ANSWERS).map(([answer, label]) => el('button', { type: 'button', class: `act small${now?.answer === answer ? '' : ' ghost'}`,
        'aria-pressed': String(now?.answer === answer), 'data-keep': `next:${answer}:${id}`, onClick: () => send(answer) }, label))), word);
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
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', onClick: () => saveFile(next, campaign.name) }, 'Save to my calendar')));
}
