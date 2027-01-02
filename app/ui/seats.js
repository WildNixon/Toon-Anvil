/**
 * Seats that were lost: the DM's, in another browser on the same computer, and a
 * player's, on a phone that broke. tools/table.py keeps them, core/session.js asks.
 */
import { el, getState, toast } from '../core/store.js';
import * as session from '../core/session.js';
import { go, refreshChrome } from '../app.js';
import { drop, offer } from './cards.js';
import { art } from './art.js';
import { classOf } from './classes.js';
import { heroPicks } from './welcome.js';
import { actionSheet } from './kit.js';

/** "I am the DM", where this is the DM's computer and the seat is not theirs. Null anywhere else. */
export function dmSeatButton({ before = null, kind = 'ghost' } = {}) {
  if (!session.atDesk()) return null;
  let busy = false;
  return el('button', { type: 'button', class: `act ${kind}`, 'data-keep': 'seat:dm', onClick: async () => {
    if (busy) return;
    const me = session.me();
    if (me && await actionSheet({ title: `This browser has the seat of ${me.name}. It is given up for the DM's, and its hero is kept and free.`,
      actions: [{ id: 'dm', label: "Take the DM's seat" }] }) !== 'dm') return;
    busy = true;
    const out = await session.reseat();
    busy = false;
    if (!out.ok) { toast(out.error || 'The seat did not change. Try again.', 'bad'); return; }
    session.setLocalRole('dm');
    before?.();
    await refreshChrome().catch(() => {});
    toast("You have the DM's seat again. The players kept theirs.", 'ok');
    go('dm-screen/main');
  } }, 'I am the DM: take my seat back');
}

const seatOf = (id) => (session.current()?.profiles || []).find((p) => p.id === id);
const heroOf = (id) => (getState().characters || []).find((c) => c.id === id);
const heldBy = (id) => (session.current()?.profiles || []).find((p) => (p.characterIds || []).includes(id));

/**
 * The heroes that other phones hold, for a player who sits on a new one: one press asks the DM.
 * Those of a seat with the same name stand open, for they are most likely the ones looked for.
 * Null when there is none.
 */
export function heldHeroes(redraw) {
  const me = session.me();
  const waits = session.askedFor();
  if (!me) return null;
  if (waits) {
    return el('div', { class: 'seat-asked', role: 'status' },
      el('p', {}, `Waiting for the DM: may you have ${heroOf(waits)?.name || 'that hero'}? This page changes by itself.`),
      el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', onClick: async () => { await session.askFor(null); redraw(); } }, 'Do not ask any more')));
  }
  const held = (getState().characters || []).map((hero) => ({ hero, by: heldBy(hero.id) })).filter((x) => x.by?.role === 'player' && x.by.id !== me.id);
  if (!held.length) return null;
  const same = (x) => x.by.name.trim().toLowerCase() === me.name.trim().toLowerCase().replace(/ \d+$/, '');
  const mine = held.some(same);
  const ask = async (hero) => {
    const out = await session.askFor(hero.id);
    if (!out.ok) toast(out.error || 'The DM was not asked. Try again.', 'bad');
    redraw();
  };
  return el('details', { class: 'more seat-held', open: mine || null, 'data-keep': 'seat:held' },
    el('summary', {}, mine ? `Were you here before? Another ${me.name} holds a hero` : 'My hero is not in the list'),
    el('p', { class: 'muted' }, 'Another phone holds these. Press yours, and the DM is asked to give it to you.'),
    heroPicks(held.sort((a, b) => same(b) - same(a)).map((x) => x.hero), (hero) => `Ask for ${hero.name || 'Unnamed'}, held by ${heldBy(hero.id)?.name || 'another player'}`, ask));
}

const askWords = ({ seat, hero }) => {
  const [who, by, name] = [seatOf(seat)?.name || 'A player', heldBy(hero)?.name || 'another player', heroOf(hero)?.name || 'a hero'];
  return { title: `${who} asks for ${name}.`, text: who === by ? `Another seat of ${by} holds it. Yes, if they have a new phone: the old seat goes.` : `${by} plays ${name} now. Yes gives it to ${who}.` };
};
const answer = async (one, yes, after) => {
  const out = await session.answerAsk(one, yes);
  if (!out.ok) toast(out.error || 'Not changed: the server did not answer', 'bad');
  after?.();
};
let up = [];
/** The card for the DM, on whatever screen they are. */
export function heroAskCards() {
  const all = session.isDm() ? session.heroAsks() : [];
  const id = ({ seat, hero }) => `seat:${seat}:${hero}`;
  for (const was of up) if (!all.some((one) => id(one) === was)) drop(was);
  up = all.map(id);
  for (const one of all) {
    offer({ id: id(one), kind: 'seat', art: () => art('class', classOf(heroOf(one.hero)), 32), ...askWords(one),
      yes: { label: 'Yes', run: () => answer(one, true) }, no: { label: 'No', run: () => answer(one, false) } });
  }
}

/** DM only, in the line of a player: their seat goes, and the hero is free. */
export function freeButton(prof, after) {
  return el('button', { type: 'button', class: 'act ghost small', 'data-keep': `seat:free:${prof.id}`, 'aria-label': `Free the seat of ${prof.name}`, onClick: async () => {
    const heroes = (prof.characterIds || []).map((id) => heroOf(id)?.name).filter(Boolean);
    const sure = await actionSheet({ title: `Free the seat of ${prof.name}? ${heroes.length ? `${heroes.join(' and ')} ${heroes.length > 1 ? 'are' : 'is'} kept, and free for anyone to pick. ` : ''}Their phone has to join again with the code.`,
      actions: [{ id: 'free', label: 'Free the seat' }] });
    if (sure !== 'free') return;
    const out = await session.freeSeat(prof.id);
    toast(out.ok ? `The seat of ${prof.name} is free` : out.error || 'Not changed: the server did not answer', out.ok ? 'ok' : 'bad');
    after();
  } }, 'Free this seat');
}
