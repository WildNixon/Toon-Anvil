/**
 * The names and words of a book that are written in more than one way, for the DM to
 * look over: in the review before anything is saved (adventure.js), and on the
 * page of an adventure that is in the World book already (adventure-pages.js).
 * core/spellings.js finds the names, and core/misread.js the ordinary words. This draws them and asks. Whoever calls it saves.
 */

import { el, inWords, toast } from '../../core/store.js';
import { compendium, dataFile } from '../../core/db.js';
import { misread } from '../../core/misread.js';
import { alike, pairKey } from '../../core/spellings.js';
import { sheetPrompt } from '../../ui/kit.js';

/** The words and the names that are spelled right. Without the list of words the names are looked at all the same. */
export async function rightWords() {
  const [file, beasts] = await Promise.all([dataFile('words.json', {}), compendium('monsters').catch(() => [])]);
  return { words: new Set(String(file.words || '').split(' ').filter(Boolean)), known: beasts.map((m) => m.name) };
}

/** What namesBlock() is given of `texts`: { groups, words }. `not` is what the DM said is right as it is. */
export function checked(texts, { words, known }, not = []) {
  return { groups: alike(texts, { known, not, real: words }), words: words.size ? misread(texts, words, { known, not }) : [] };
}

const times = (n) => (n === 1 ? 'once' : n === 2 ? 'twice' : `${n} times`);
const pagesOf = (pages) => (!pages.length ? '' : pages.length > 4 ? `, pages ${pages.slice(0, 3).join(', ')} and more` : `, ${pages.length > 1 ? 'pages' : 'page'} ${inWords(pages.map(String))}`);

const ROWS = 15;             // so many at a time: a bad scan has hundreds
const typed = { from: '', to: '' };       // what stands in the two fields, while the page is drawn again

/**
 * `onFix(fixes)` puts [{ from, to }] right everywhere. `onApart(keys)` is told
 * which are two names, and `onRight(words)` which words are right as they are. `undo` is there while the last correction can be undone.
 */
export function namesBlock({ groups, words = [], busy = false, id, onFix, onApart, onRight, undo = null, said = '', shared = false }) {
  const button = (words, onClick, more = {}) => el('button', { type: 'button', class: 'act small ghost', disabled: busy, onClick, ...more }, words);
  const sure = groups.flatMap((g) => g.forms.filter((f) => f.sure).map((f) => ({ from: f.text, to: g.keep })));
  // A name whose other spellings are all sure needs no question of its own.
  const open = groups.filter((g) => g.forms.slice(1).some((f) => !f.sure));
  const others = (g, keep) => g.forms.filter((f) => f.text !== keep).map((f) => ({ from: f.text, to: keep }));

  const row = (g) => el('li', { class: 'adv-row names-row', 'data-name': g.keep },
    el('ul', { class: 'names-forms' }, g.forms.map((f, i) => el('li', {}, el('strong', {}, f.text), ` ${times(f.n)}${pagesOf(f.pages)}`,
      i && f.says ? el('q', { class: 'muted fine' }, f.says) : null,
      // One of several may be a name of its own.
      i && g.forms.length > 2 ? button('A different name', () => onApart([pairKey(g.keep, f.text)]), { 'aria-label': `${f.text} is a different name` }) : null))),
    el('div', { class: 'btnrow' },
      g.forms.map((f, i) => button(`Write ${f.text}`, () => onFix(others(g, f.text)), { class: `act small${i ? ' ghost' : ''}`, 'aria-label': `Write ${f.text} everywhere` })),
      button('Write it another way', async () => {
        const name = (await sheetPrompt({ title: 'How is it written?', label: 'The right spelling', value: g.keep }))?.trim().slice(0, 120);
        if (name) onFix(g.forms.filter((f) => f.text !== name).map((f) => ({ from: f.text, to: name })));
      }, { 'aria-label': `Write ${g.keep} another way` }),
      button(g.forms.length > 2 ? 'All are different names' : 'Two different names', () => onApart(g.forms.slice(1).map((f) => pairKey(g.keep, f.text))),
        { 'aria-label': `${inWords(g.forms.map((f) => f.text))} are different names` })));

  const field = (key, label) => el('label', { class: 'field' }, el('span', {}, label), el('input', { type: 'text', maxlength: '120', value: typed[key], disabled: busy, 'data-keep': `${id}-names-${key}`,
    onInput: (e) => { typed[key] = e.target.value; } }));
  const change = () => {
    const [from, to] = [typed.from.trim(), typed.to.trim()];
    if (!from || !to || from === to) { toast('Type the name as it stands, and as it should be', 'warn'); return; }
    typed.from = '';
    typed.to = '';
    onFix([{ from, to }]);
  };

  const wrong = words.filter((w) => w.sure);
  const every = [...sure, ...wrong.map(({ from, to }) => ({ from, to, word: true }))];
  const perhaps = words.filter((w) => !w.sure);
  const wordRow = (w) => el('li', { class: 'adv-row names-row', 'data-word': w.from }, el('div', { class: 'adv-head' },
    el('span', { class: 'grow' }, el('strong', {}, w.from), ` ${times(w.n)}${pagesOf(w.pages)} `, el('q', { class: 'muted fine' }, w.says)),
    button(`Write ${w.to}`, () => onFix([{ from: w.from, to: w.to, word: true }]), { class: 'act small', 'aria-label': `Write ${w.to} for ${w.from}` }),
    button('It is right', () => onRight([w.from.toLowerCase()]), { 'aria-label': `${w.from} is right` })));
  const more = (all) => (all.length > ROWS ? el('p', { class: 'muted fine' }, `${all.length - ROWS} more come up when these are done.`) : null);
  const fixed = (all, most) => all.slice(0, most).map((f) => `${f.from} to ${f.to}`).join(', ');

  return el('section', { class: 'names-check', 'aria-label': 'Spelling to check' }, el('h4', {}, 'Check the spelling'),
    el('p', { class: 'muted fine' }, every.length || groups.length || words.length ? 'Reading a PDF can take one letter for another. What you correct here is corrected everywhere: in titles, texts, monsters, people and places.'
      : 'No name was found that is written in more than one way, and no word that looks wrong.'),
    shared ? el('p', { class: 'muted fine' }, 'Another campaign has this book too. Its monsters and items are the same ones, so their names change there as well. Its pages stay as they are.') : null,
    said ? el('p', { class: 'fine', role: 'status' }, said) : null,
    every.length || undo ? el('div', { class: 'btnrow' },
      every.length ? button(every.length === 1 ? 'Correct the sure one' : `Correct the ${every.length} sure ones`, () => onFix(every), { class: 'act' }) : null,
      undo ? button('Undo the last correction', undo) : null) : null,
    every.length ? el('details', { class: 'desk-fold', 'data-keep': `${id}-names-sure`, 'data-opened': 'false' }, el('summary', {}, 'Which ones are sure'),
      el('p', { class: 'muted fine' }, 'Only a sign, a space or a letter that is often misread is different, or the right one is met far more often.'),
      sure.length ? el('p', { class: 'fine' }, `Names: ${fixed(sure, 400)}.`) : null, wrong.length ? el('p', { class: 'fine' }, `Words: ${fixed(wrong, 400)}.`) : null) : null,
    open.length ? el('h5', {}, 'Is this one name?') : null,
    open.length ? el('ul', { class: 'adv-rows' }, open.slice(0, ROWS).map(row)) : null, more(open),
    perhaps.length ? el('h5', {}, 'Is this word wrong?') : null,
    perhaps.length ? el('ul', { class: 'adv-rows' }, perhaps.slice(0, ROWS).map(wordRow)) : null, more(perhaps),
    el('details', { class: 'desk-fold', 'data-keep': `${id}-names-any`, 'data-opened': 'false' }, el('summary', {}, 'Change any name everywhere'),
      el('div', { class: 'names-any' }, field('from', 'It says'), field('to', 'It should say'), button('Change it everywhere', change, { class: 'act small' }))));
}
