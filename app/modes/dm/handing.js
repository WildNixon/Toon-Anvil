/**
 * What the World book adds to a handout: its picture, and putting it on the
 * players' phones. The rules of both are in core/pages.js.
 *
 * A picture is drawn again here before it is saved, whatever it was. That makes
 * it small enough for a phone, turns a drawing with a script in it into plain
 * dots, and leaves out where a photograph was taken.
 */

import { el, toast } from '../../core/store.js';
import { changePage, hasPicture, partsOf, shownTo } from '../../core/pages.js';
import { asReader } from '../../core/quests.js';
import { heroesFor, openTo, pageItem, pictureItem } from '../../core/reveal.js';
import { takeBack, tellNow, undoStrip, wholeOf } from './reveal.js';
import * as session from '../../core/session.js';
import { askSheet } from '../../ui/kit.js';
import { openHandout, thumb } from '../../ui/handout.js';

const LONG = 1800;           // dots on the longer side: a letter is readable at twice a phone's width

/** A file as a picture of a sensible size, or a sentence for the DM. */
export async function smaller(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const [w, h] = [img.naturalWidth || 1000, img.naturalHeight || 1000];
    const by = Math.min(1, LONG / Math.max(w, h));
    const canvas = el('canvas', { width: String(Math.max(1, Math.round(w * by))), height: String(Math.max(1, Math.round(h * by))) });
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#fff';                              // paper, where a sketch has nothing
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(img, 0, 0, canvas.width, canvas.height);
    const out = canvas.toDataURL('image/jpeg', 0.85);
    if (!out.startsWith('data:image/jpeg')) throw new Error('no picture');
    return out;
  } catch {
    throw new Error('This browser cannot open that picture. Try a PNG or a JPEG.');
  } finally { URL.revokeObjectURL(url); }
}

// Pasting works wherever on the page the DM is, while a handout is open.
let paste = null;            // { box, take }
document.addEventListener('paste', (e) => {
  if (!paste?.box.isConnected) return;
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith('image/'));
  // Words copied from a document come with a picture of them. They are words.
  if (!file || (e.target.closest?.('textarea, input') && e.clipboardData.getData('text/plain'))) return;
  e.preventDefault();
  paste.take(file);
});

const FOR = [['dm', 'Only you'], ['party', 'The whole party']];

/**
 * `host` is what reveal.js wants of a screen: { act, redraw, campaign }.
 * `set(patch)` saves fields, `names(ids)` is heroes in words, `readers(open,
 * said)` the book's own line about who can see a thing.
 */
export function handoutFields(page, { host, set, names, readers }) {
  const has = hasPicture(page);
  const now = has ? openTo(page, pictureItem(page)) : [];
  const some = Array.isArray(page.pictureWho) && page.pictureWho.length > 0;
  const who = page.pictureWho === 'party' ? 'party' : some ? 'some' : 'dm';
  const take = async (file) => {
    let picture;
    try { picture = await smaller(file); } catch (err) { toast(err.message, 'bad'); return; }
    await set({ picture });
  };
  const input = el('input', { type: 'file', accept: 'image/*', hidden: true, 'aria-label': 'Picture file',
    onChange: () => { if (input.files[0]) take(input.files[0]); } });
  const pick = el('select', { 'aria-label': 'Who can see the picture' },
    [...FOR, ...(some ? [['some', `Only ${names(page.pictureWho)}`]] : [])]
      .map(([value, said]) => el('option', { value, selected: value === who }, said)));
  // On a page that is open, choosing is telling them.
  pick.addEventListener('change', () => (pick.value === 'party' && shownTo(page) === true
    ? tellNow(page, pictureItem(page), 'party', host) : set({ pictureWho: pick.value === 'some' ? page.pictureWho : pick.value })));
  const said = now === 'party' ? readers(true, 'Players can see this picture')
    : now.length ? readers(true, `Only ${names(now)} can see this picture`) : readers(false);
  const box = el('div', { class: 'book-field handout-pick' },
    el('div', { class: 'book-label' }, el('span', { class: 'handout-label' }, 'Picture'), has ? said : null),
    has ? el('button', { class: 'handout-thumb', 'aria-label': 'Look at the picture', onClick: () => openHandout({ ...page, parts: [] }) },
      thumb(page)) : null,
    el('div', { class: 'btnrow' },
      el('button', { class: 'act ghost small', 'data-keep': 'handout:pick', onClick: () => input.click() }, has ? 'Another picture' : 'Add a picture'),
      has ? pick : null,
      has ? el('button', { class: 'act ghost small', onClick: () => {
        if (window.confirm('Remove the picture from this handout?')) set({ picture: null, pictureWho: 'dm' });
      } }, 'Remove picture') : null, input),
    el('p', { class: 'fine' }, 'You can also paste one.'),
    has ? undoStrip(page, pictureItem(page), host) : null);
  paste = { box, take };
  return page.kind === 'handout' ? [box, showing(page, { host, names })] : [box];
}

/** "Show it now", and since when it is out. */
function showing(page, { host, names }) {
  const out = shownTo(page) === true || shownTo(page).length ? page.given || null : null;
  const parts = partsOf(page).filter((p) => p.text.trim());
  const empty = !parts.length && !hasPicture(page);
  const to = out && (out.who === 'party' ? 'the whole party' : names(out.who || []));
  return el('div', { class: 'book-field handout-now' },
    undoStrip(page, pageItem(page), host),
    out ? el('p', {}, `Shown to ${to} at ${new Date(out.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}.`) : null,
    el('div', { class: 'btnrow' },
      el('button', { class: 'act', disabled: empty, 'data-keep': 'handout:show', onClick: () => ask(page, host) }, out ? 'Show it again' : 'Show it now'),
      el('button', { class: 'act ghost', disabled: empty, 'aria-pressed': String(page.tonight === true), 'data-keep': 'handout:tonight',
        'aria-label': 'Ready for tonight: this handout', title: 'Puts it on the "Ready to reveal" list on the Stage and the Deck',
        onClick: () => host.act(() => changePage(page, (n) => ({ ...n, tonight: n.tonight !== true })), `${page.id}:pin`) }, 'Ready for tonight'),
      shownTo(page).length || shownTo(page) === true ? el('button', { class: 'act ghost', onClick: () => takeBack(page, host) }, 'Take it back') : null),
    el('p', { class: 'fine' }, empty ? 'Add a picture or write its text first.'
      : '"Show it now" opens it on their phones. "Reveal", under a text, only puts that in their notes.'));
}

async function ask(page, host) {
  const heroes = heroesFor(host.campaign);
  const parts = partsOf(page).filter((p) => p.text.trim());
  const things = [...(hasPicture(page) ? [['picture', 'The picture']] : []),
    ...parts.map((p, i) => [p.id, `${parts.length > 1 ? `Part ${i + 1}` : 'The text'}: ${p.text.trim().slice(0, 40)}`])];
  const last = page.given?.who;
  const choice = await askSheet('Show it now', (done) => {
    const box = (label, on) => {
      const input = el('input', { type: 'checkbox', checked: on });
      return { input, row: el('label', { class: 'handout-tick' }, input, ' ', label) };
    };
    const party = box('The whole party', !Array.isArray(last));
    const each = heroes.map((h) => ({ id: h.id, ...box(h.name || 'No name', Array.isArray(last) && last.includes(h.id)) }));
    // One or the other: the party is everybody, and a hero is not the party.
    party.input.addEventListener('change', () => { if (party.input.checked) for (const h of each) h.input.checked = false; });
    for (const h of each) h.input.addEventListener('change', () => { if (h.input.checked) party.input.checked = false; });
    // A part that is the DM's own stays so until it is ticked by hand.
    const usual = wholeOf(page);
    const what = things.map(([id, label]) => ({ id, ...box(label, usual.includes(id)) }));
    const wrong = el('p', { class: 'form-err', role: 'alert' });
    return el('div', { class: 'handout-ask' },
      el('fieldset', {}, el('legend', {}, 'Who gets it'), party.row, each.map((h) => h.row)),
      el('fieldset', {}, el('legend', {}, 'What they get'), what.map((w) => w.row)), wrong,
      el('button', { type: 'button', class: 'act sheet-act', onClick: () => {
        const who = party.input.checked ? 'party' : each.filter((h) => h.input.checked).map((h) => h.id);
        const ids = what.filter((w) => w.input.checked).map((w) => w.id);
        if (!who.length || !ids.length) { wrong.textContent = who.length ? 'Choose what they get.' : 'Choose who gets it.'; return; }
        done({ who, what: ids });
      } }, 'Show it'));
  });
  if (!choice) return;
  const shown = await tellNow(page, pageItem(page), choice.who, host, { what: choice.what, now: true });
  if (!shown) return;
  if (session.isOpen()) { toast('It is on their phones', 'ok'); return; }
  // Nobody is at a table: this device is handed round.
  const seen = asReader(shown, choice.who === 'party' ? null : choice.who[0]);
  if (seen) openHandout(seen);
}
