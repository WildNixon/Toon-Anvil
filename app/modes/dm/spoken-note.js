/**
 * A note the DM speaks: hold the button, or the key V, and say it. Let go, and
 * whisper.cpp on this computer writes it down (core/spoken.js). What comes back
 * is a draft. The DM corrects it and keeps it, or throws it away, and until then
 * it is nowhere but on this screen.
 *
 * A kept note is a part of a page of the evening, "Notes of the evening", which
 * is the DM's alone like every page nobody was shown. So it is read, changed and
 * removed in the World book with the other pages.
 *
 * Where there is no such program, or no microphone, nothing of this is drawn.
 * Settings says how to get it.
 */

import { el, selfPainting, repaint, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as session from '../../core/session.js';
import { isAway } from '../../core/campaign.js';
import { addPart, longHash, newPage, newPart } from '../../core/pages.js';
import { MOST_MS, canRecord, listen, whisperHere, writeDown } from '../../core/spoken.js';
import * as columns from './columns.js';
import { openInBook } from './shared.js';
import { btn, fine } from './screen-parts.js';

const MARK = 'data-spoken';
const ASK_AGAIN = 60000;

let S = null;                 // the screen as it was drawn last
let there = false;            // the program answers
let askedAt = -Infinity;
let stage = 'idle';           // 'opening', 'listening', 'writing'
let hold = null;              // { of, name, over, stop, timer } while the button or the key is down: the campaign it was begun in
const drafts = new Map();     // campaign id -> { text, n }: `n` is another one when words were added, so its field starts from them
let fields = 0;               // the last `n`
let said = '';                // why nothing came of the last one
let saving = false;

const draw = () => repaint(MARK);
const setDraft = (of, text) => { fields += 1; drafts.set(of, { text, n: fields }); };
/** Nothing came of it. As a toast too: the side may be folded, and then the DM would take the note for written. */
const failed = (why) => { said = why; toast(why, 'warn'); };

function look() {
  if (performance.now() - askedAt < ASK_AGAIN) return;
  askedAt = performance.now();
  whisperHere().then((got) => { const was = there; there = Boolean(got?.found); if (was !== there) draw(); });
}
const mayHold = () => Boolean(there && canRecord() && session.isDm() && S?.campaign && !isAway(S.campaign));

/* ---- the plain mark, wherever on the desk the DM is ---- */

let mark = null;
function tellAll() {
  mark?.remove();
  mark = stage === 'listening' ? el('div', { class: 'spoken-mark', role: 'status' }, el('span', { class: 'spoken-dot', 'aria-hidden': 'true' }), 'Listening. Let go when you are done.') : null;
  if (mark) document.body.append(mark);
  draw();
}

/* ---- holding it ---- */

async function begin() {
  if (hold || stage !== 'idle' || !mayHold()) return;
  const mine = hold = { of: S.campaign.id, name: S.campaign.name, over: false, stop: null, timer: 0 };
  said = '';
  stage = 'opening';
  tellAll();
  const got = await listen();
  if (!got.ok) { hold = null; stage = 'idle'; failed(got.reason); tellAll(); return; }
  mine.stop = got.stop;
  // The browser asked first, and meanwhile the button was let go.
  if (mine.over) { hold = null; stage = 'idle'; failed('The microphone is open to the app now. Hold it down and speak.'); await got.stop(); tellAll(); return; }
  stage = 'listening';
  mine.timer = setTimeout(() => { if (hold === mine) { toast('Two minutes is the most for one note. It is being written down.', 'ok'); end(); } }, MOST_MS);
  tellAll();
}

async function end() {
  const mine = hold;
  if (!mine || mine.over) return;
  mine.over = true;
  if (!mine.stop) return;               // begin() sees it
  clearTimeout(mine.timer);
  stage = 'writing';
  tellAll();
  const wav = await mine.stop();
  const got = wav ? await writeDown(wav) : { ok: false, reason: 'There was no sound in that. Hold it down while you speak.' };
  hold = null;
  stage = 'idle';
  if (got.ok) {
    const before = drafts.get(mine.of)?.text.trim();
    setDraft(mine.of, before ? `${before}\n${got.text}` : got.text);
    if (S?.campaign?.id === mine.of) columns.shut(false);
    else toast(`Your note waits in ${mine.name}, where you began it.`, 'ok');
  } else failed(got.reason);
  tellAll();
  document.querySelector(`[${MARK}]`)?.scrollIntoView({ block: 'nearest' });
}

let key = null;                          // the key that holds it
/** The key went down: desk-keys.js. False when there is nothing to hold. */
export function holdKey(pressed) {
  if (!mayHold() || hold || stage !== 'idle') return false;
  key = pressed;
  begin();
  return true;
}
document.addEventListener('keyup', (e) => {
  if (!key || (e.key.length === 1 ? e.key.toLowerCase() : e.key) !== key) return;
  key = null;
  end();
}, true);
for (const ev of ['pointerup', 'pointercancel']) document.addEventListener(ev, () => { if (hold && !key) end(); });
// Another window is in front, and will hear of the button or the key instead of us.
window.addEventListener('blur', () => { key = null; end(); });
document.addEventListener('visibilitychange', () => { if (document.hidden) { key = null; end(); } });

/* ---- keeping it ---- */

const eveningOf = (campaign) => {
  const at = session.isOpen() && session.started() ? new Date(session.current()?.createdAt || Date.now()) : new Date();
  const day = [at.getFullYear(), at.getMonth() + 1, at.getDate()].join('-');
  return { id: `pg-${longHash(`notes\n${campaign.id}\n${day}`)}`, name: `Notes of the evening, ${at.toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' })}` };
};

async function keep(campaign) {
  const text = drafts.get(campaign.id)?.text.trim();
  if (!text || saving) return;
  saving = true;
  draw();
  try {
    const { id, name } = eveningOf(campaign);
    const { record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'lore', name }), id, parts: [] });
    const page = await addPart(record, newPart(text));
    // Only what was kept goes. What was spoken meanwhile stands after it, and stays.
    const now = drafts.get(campaign.id)?.text.trim() || '';
    const rest = now.startsWith(text) ? now.slice(text.length).trim() : now;
    if (rest) setDraft(campaign.id, rest); else drafts.delete(campaign.id);
    S.put(page);
    toast('The note is kept. Only you can read it.', 'ok');
  } catch (err) { toast(err.message || String(err), 'bad'); }
  saving = false;
  draw();
}

/* ---- what is drawn ---- */

const SAYS = { opening: 'Opening the microphone.', listening: 'Listening. Let go when you are done.', writing: 'Writing it down.' };

function inside() {
  const { campaign } = S;
  const mine = drafts.get(campaign?.id);
  if (!mine && !mayHold()) return [];
  const { id } = eveningOf(campaign);
  const kept = S.pages.find((p) => p.id === id);
  const n = (kept?.parts || []).length;
  const button = el('button', { type: 'button', class: `act small spoken-hold${stage === 'listening' ? ' is-on' : ''}`, 'data-keep': 'spoken:hold', 'aria-pressed': String(stage === 'listening'), disabled: stage === 'writing' || !mayHold(),
    onPointerdown: (e) => { if (e.button === 0) begin(); },
    onKeydown: (e) => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); e.stopPropagation(); holdKey(e.key); } } }, 'Hold to speak');
  return [el('h2', { class: 'desk-side-name' }, 'A spoken note'),
    el('div', { class: 'btnrow spoken-row' }, button, el('kbd', { 'aria-hidden': 'true' }, 'V'),
      n ? btn(n === 1 ? '1 note tonight' : `${n} notes tonight`, () => openInBook('pages', id), { keep: 'spoken:read', name: 'Read the notes of tonight' }) : null),
    el('p', { class: 'muted fine', role: 'status' }, SAYS[stage] || said || 'It is written down on this computer. The sound is not kept.'),
    ...(mine ? [el('textarea', { 'aria-label': 'What you said', 'data-keep': `spoken:draft:${mine.n}`, rows: '4', maxlength: '8000', readonly: saving || null, onInput: (e) => { mine.text = e.target.value; } }, mine.text),
      el('div', { class: 'btnrow' }, btn('Keep the note', () => keep(campaign), { kind: 'small', keep: 'spoken:keep', off: saving }),
        btn('Throw it away', () => { drafts.delete(campaign.id); draw(); }, { keep: 'spoken:drop', off: saving }))] : [])];
}

/** For the side of the desk. It is there also while it is empty, because the program may be started later. */
export function spokenNote(screen) {
  S = screen;
  if (!canRecord() || !screen.campaign || isAway(screen.campaign)) return null;
  look();
  return selfPainting(MARK, inside, { class: 'desk-spoken' });
}
