/**
 * "Spoken lines": who gets which of the DM's ElevenLabs voices, and having the
 * lines recorded out of the credits the plan has left (tools/voicelines.py). One
 * line goes at a time, so Stop is at once, and what is made is there at once.
 */

import { el, toast } from '../../core/store.js';
import { authHeaders, serverBase } from '../../core/db.js';
import { lineId, linesAre, playLine, readLines, shown } from '../dm/lines.js';

async function ask(path, body = null) {
  const res = await fetch(`${serverBase()}${path}`, { headers: { 'Content-Type': 'application/json', ...authHeaders() },
    ...(body ? { method: 'POST', body: JSON.stringify(body) } : {}) });
  const said = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(said.error || `The server said ${res.status}.`);
  return said;
}

const count = (n) => n.toLocaleString('en-US');
const sum = (rows) => rows.reduce((n, r) => n + r.credits, 0);

export function spokenLines() {
  const box = el('div', { class: 'lines-maker' }, el('p', { class: 'muted' }, 'Reading the list...'));
  let book = null;
  let made = {};
  let desk = null;            // what the service says: credits, voices, what is missing
  let wrong = '';
  let going = null;           // { done, of, stop } while lines are being made

  const missing = () => (desk?.missing || []).filter((r) => !made[r.id]);
  const firstOf = (who) => { const [kind] = Object.keys(book.speakers[who].lines); return lineId(who, kind, 0); };
  const has = (who) => Object.keys(made).some((id) => id.startsWith(`${who}-`));

  async function look() {
    wrong = '';
    try { desk = await ask('/api/lines/desk'); } catch (err) { desk = null; wrong = err.message; }
    draw();
  }

  /** One, with the voice its speaker has now. */
  async function one(row) {
    const said = await ask('/api/lines/make', { id: row.id, credits: row.credits, voice: desk.cast[row.speaker].id, model: desk.model });
    made = said.made;
    desk.left = said.left;
    linesAre(made);
  }

  async function run(rows) {
    if (going) return;
    going = { done: 0, of: rows.length, stop: false };
    draw();
    try {
      for (const r of rows) {
        if (going.stop || !box.isConnected) break;
        await one(r);
        going.done += 1;
        draw();
      }
      toast(`${going.done} ${going.done === 1 ? 'line' : 'lines'} recorded`, 'ok');
    } catch (err) { wrong = err.message; }
    going = null;
    draw();
  }

  async function voiceFor(who, voice) {
    try {
      await ask('/api/lines/cast', { speaker: who, voice });
      desk.cast[who] = { id: voice, name: desk.voices.find((v) => v.id === voice).name };
    } catch (err) { toast(`Not saved: ${err.message}`, 'bad'); }
    draw();
  }

  const b = (does, words, onClick, { look: kind = 'ghost', off = false, name = null } = {}) => el('button', { type: 'button', class: `act small ${kind}`, 'data-does': does, 'aria-label': name, disabled: off || null, onClick }, words);

  function person(who) {
    const s = book.speakers[who];
    const id = firstOf(who);
    const text = Object.values(s.lines)[0][0];
    const cast = desk.cast[who];
    const cost = desk.missing.find((r) => r.id === id)?.credits ?? Math.ceil(text.length);
    return el('li', { 'data-speaker': who }, el('strong', {}, s.label),
      el('select', { 'aria-label': `The voice of the ${s.label}`, 'data-does': `voice:${who}`, disabled: Boolean(going) || null, onChange: (e) => voiceFor(who, e.target.value) },
        cast ? null : el('option', { value: '', selected: true }, 'Choose a voice'),
        desk.voices.map((v) => el('option', { value: v.id, selected: v.id === cast?.id || null }, v.name))),
      made[id] ? b(`hear:${who}`, 'Hear it', () => playLine(id), { name: `Hear the ${s.label}` }) : null,
      b(`try:${who}`, `${made[id] ? 'Record it again' : 'Try it'} (${cost})`, () => run([{ id, speaker: who, credits: cost }]), { off: Boolean(going) || !cast, name: `${made[id] ? 'Record it again' : 'Try it'}, the ${s.label}: ${cost} credits` }),
      el('span', { class: 'muted fine' }, shown(text)));
  }

  function draw() {
    if (!book) return;
    const at = document.activeElement?.closest?.('[data-does]')?.dataset.does;
    const all = Object.values(book.speakers).reduce((n, s) => n + Object.values(s.lines).flat().length, 0);
    const parts = [el('p', { class: 'muted' }, `${Object.keys(made).length} of ${all} lines are recorded. You find them in a talk, in an open shop, and under "Spoken lines" beside the Screen. `
      + 'They are files in data/lines on the computer that runs the app. Do not share that folder: ElevenLabs may not let single files be passed on.')];
    if (wrong) parts.push(el('p', { class: 'form-err', role: 'alert' }, wrong));
    if (!desk) parts.push(el('div', { class: 'btnrow' }, b('look', wrong ? 'Look again' : 'See the voices and the credits', look, { look: '' })));
    else {
      const todo = missing().filter((r) => desk.cast[r.speaker]);
      const firsts = Object.keys(book.speakers).filter((who) => !has(who)).map((who) => todo.find((r) => r.id === firstOf(who))).filter(Boolean);
      const when = desk.resets ? new Date(desk.resets * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long' }) : null;
      parts.push(el('p', {}, el('strong', {}, `${count(desk.left)} credits left`), when ? `, until ${when}.` : '.', ` The ${count(todo.length)} lines still to record take ${count(sum(todo))}.`,
        sum(todo) > desk.left ? ' It stops when the credits are used up, and every speaker has something to say by then.' : ''));
      parts.push(el('div', { class: 'btnrow' },
        going ? b('stop', going.stop ? 'Stopping...' : 'Stop', () => { going.stop = true; draw(); }, { look: '', off: going.stop }) : null,
        !going && firsts.length ? b('firsts', `One of each speaker (${count(sum(firsts))} credits)`, () => run(firsts), { look: '' }) : null,
        !going && todo.length ? b('all', `All the rest (${count(sum(todo))} credits)`, () => run(todo), { look: firsts.length ? 'ghost' : '' }) : null),
      el('p', { class: 'muted fine', role: 'status' }, going ? `Recording ${Math.min(going.done + 1, going.of)} of ${going.of}. Leave this page open.` : 'The words go to ElevenLabs, and nothing else does. No more is used than your plan has left.'),
      el('ul', { class: 'line-cast', 'aria-label': 'Who has which voice' }, Object.keys(book.speakers).map(person)));
    }
    box.replaceChildren(...parts);
    if (at) box.querySelector(`[data-does="${at}"]:not(:disabled)`)?.focus();
  }

  readLines({ again: true }).then((got) => { ({ book, made } = got); draw(); },
    (err) => box.replaceChildren(el('p', { class: 'form-err', role: 'alert' }, `The list could not be read: ${err.message}`)));
  return box;
}
