/**
 * "Creatures without a stat block": the list, on the review of a book
 * (adventure.js) and on the adventure's own page in the World book
 * (adventure-pages.js). For each the DM presses a stand-in, makes one, or says
 * that it is no creature. The app never picks by itself.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { blankFoe, challengeOf, crWords, foeFrom, foeWrong, lackingIn, measures, numbersOf, standIns } from '../../core/lacking.js';
import { DAMAGE_TYPES } from '../../core/engine.js';
import { readThing } from '../../core/scene-things.js';
import { goesOut } from '../../core/providers.js';
import { askSheet } from '../../ui/kit.js';
import { openMonster } from './shared.js';
import { IDEA, booksOut, priceWords, whoDoes, writeAll, writingNow } from './screen-model.js';
import { btn, fine } from './screen-parts.js';

const plain = (s) => String(s || '').trim().toLowerCase().replace(/[\s-]+/g, ' ');
const FIRST = 12;

/** Those of a book that wait for a word of the DM, and what was said of the others. */
export const lackingOf = (texts, beasts, more = []) => lackingIn(texts, [...beasts.map((m) => m.name), ...more]);

/**
 * { rows, beasts, stands, level, campaign, busy, all, onPick(rows, to), onAll(), redraw }
 * `stands` is [{ name, to }]. `all`: is the whole list open?
 */
export function lackingBox({ rows, beasts, stands = [], level = 3, campaign = null, busy = false, all = false, onPick, onAll, redraw }) {
  const said = new Map(stands.map((s) => [plain(s.name), s]));
  const nameOf = (id) => beasts.find((m) => m.id === id)?.name || 'a stat block that is gone';
  const open = rows.filter((r) => !said.has(r.key));
  if (!rows.length && !stands.length) return el('p', { class: 'muted fine' }, 'Every creature that is named in a fight has its stat block.');
  const shown = all ? open : open.slice(0, FIRST);
  return el('div', { class: 'lacking' },
    el('p', { class: 'muted fine' }, 'The book names them and gives no numbers. Say once who stands in, and every place in the book links there.'),
    shown.length ? el('ul', { class: 'adv-rows' }, shown.map((r) => el('li', { class: 'adv-row', 'data-lacking': r.key },
      el('div', { class: 'adv-head' }, el('strong', {}, r.name), el('span', { class: 'muted fine' }, [`${r.places} ${r.places === 1 ? 'place' : 'places'}`, r.most > 1 && `up to ${r.most}`, r.page && `page ${r.page}`].filter(Boolean).join(', '))),
      el('p', { class: 'fine muted' }, `"${r.line}"`),
      el('div', { class: 'btnrow' }, ...standIns(r.name, beasts, { line: r.line, level }).map((m) => btn(`${m.name} (CR ${m.crText ?? m.cr})`, () => onPick(r, m.id), { name: `${r.name}: use ${m.name}`, keep: `lack:${r.key}:${m.id}`, off: busy })),
        btn('Another', async () => { const id = await pickOne(r, beasts); if (id) onPick(r, id); }, { name: `${r.name}: another stat block`, keep: `lack:other:${r.key}`, off: busy }),
        btn('Make one', async () => { const made = await makeFoe({ name: r.name, line: r.line, beasts, level, campaign, redraw }); if (made) onPick(r, made.id, made); }, { name: `Make a stat block: ${r.name}`, keep: `lack:make:${r.key}`, off: busy }),
        btn('No creature', () => onPick(r, null), { name: `${r.name} is no creature`, keep: `lack:none:${r.key}`, off: busy }))))) : null,
    open.length > shown.length ? el('div', { class: 'btnrow' }, btn(`Show the other ${open.length - shown.length}`, onAll, { keep: 'lack:all' })) : null,
    stands.length ? el('ul', { class: 'adv-rows is-said' }, stands.map((s) => el('li', { class: 'adv-row', 'data-stands': plain(s.name) }, el('div', { class: 'adv-head' },
      el('span', {}, s.name, ': ', s.to ? el('button', { type: 'button', class: 'book-link', onClick: () => openMonster(s.to) }, nameOf(s.to)) : 'no creature'),
      btn('Change', async () => { const id = await pickOne(s, beasts); if (id) onPick(s, id); }, { name: `Change who stands in for ${s.name}`, keep: `lack:change:${plain(s.name)}`, off: busy }))))) : null);
}

/** Any of them, by typing. Resolves its id, or null. */
function pickOne(r, beasts) {
  return askSheet(`Who stands in for ${r.name}?`, (done) => {
    const field = el('input', { type: 'text', list: 'lack-names', 'aria-label': 'Name of the stat block', autocomplete: 'off' });
    return [field, el('datalist', { id: 'lack-names' }, beasts.map((m) => el('option', { value: m.name }, `CR ${m.crText ?? m.cr}`))),
      el('button', { type: 'button', class: 'act sheet-act', onClick: () => { const m = beasts.find((x) => plain(x.name) === plain(field.value)); if (m) done(m.id); else toast('There is no stat block of that name', 'warn'); } }, 'Use it')];
  });
}

/* ---- one of the DM's own ---- */

/**
 * The form, filled from the nearest stat block. Saved on "Keep" among the DM's
 * own monsters, as one made for this campaign. Resolves the record, or null.
 */
export function makeFoe({ name, line = '', beasts, level = 3, campaign = null, redraw = () => {} }) {
  const near = standIns(name, beasts, { line, level, most: 6 });
  const rules = beasts.filter((m) => !m.custom);
  const sizes = measures(rules);
  let form = blankFoe(name, near[0]);
  return askSheet(`A stat block for ${name}`, (done) => {
    const box = el('div', { class: 'foe-form' });
    const set = (key, num) => (e) => { form[key] = num ? Number(e.target.value) : e.target.value; rate(); };
    const field = (label, key, { num = false, long = 80 } = {}) => el('label', { class: 'field' }, el('span', { class: 'eyebrow' }, label), el('input', { type: num ? 'number' : 'text', value: String(form[key]), maxlength: String(long), 'data-foe': key, onInput: set(key, num) }));
    const says = el('p', { class: 'fine', role: 'status' });
    const keep = el('button', { type: 'button', class: 'act sheet-act', 'data-foe': 'keep', onClick: async () => {
      const like = beasts.find((m) => m.id === form.like);
      const rec = foeFrom(form, like, sizes, campaign);
      try {
        // One of this name that was made before is this one, changed.
        await db.put('custom-monsters', { ...rec, updatedAt: (await db.get('custom-monsters', rec.id).catch(() => null))?.updatedAt });
        toast(`${rec.name} is among your monsters, made for this campaign`, 'ok');
        done(rec);
      } catch (err) { toast(err.message || String(err), 'bad'); }
    } }, 'Keep it');
    const rate = () => {
      const wrong = foeWrong(form);
      keep.disabled = Boolean(wrong);
      says.textContent = wrong || `That is challenge ${crWords(challengeOf(numbersOf(form), sizes))}, by its own numbers.`;
    };
    const draw = () => {
      box.replaceChildren(
        el('label', { class: 'field' }, el('span', { class: 'eyebrow' }, 'Like'), el('select', { 'data-foe': 'like', onChange: (e) => { form = { ...blankFoe(form.name, beasts.find((m) => m.id === e.target.value)), text: form.text }; draw(); } },
          [...new Set([...near, ...beasts.filter((m) => m.id === form.like), ...rules])].map((m) => el('option', { value: m.id, selected: m.id === form.like || null }, `${m.name}, CR ${m.crText ?? m.cr}`)))),
        field('Name', 'name'), el('div', { class: 'foe-row' }, field('Armor Class', 'ac', { num: true }), field('Hit points', 'hp', { num: true }), field('Speed', 'speed')),
        el('div', { class: 'foe-row' }, field('Attacks in a round', 'times', { num: true })),
        ...form.hits.map((h, i) => { const put = (key, num) => (e) => { h[key] = num ? Number(e.target.value) : e.target.value; rate(); };
          const one = (label, key, num) => el('label', { class: 'field' }, el('span', { class: 'eyebrow' }, label), el('input', { type: num ? 'number' : 'text', value: String(h[key]), 'data-foe': `${key}-${i}`, onInput: put(key, num) }));
          return el('div', { class: 'foe-row' }, one('Attack', 'name'), one('To hit', 'hit', true), one('Damage', 'dice'), el('label', { class: 'field' }, el('span', { class: 'eyebrow' }, 'Kind'), el('select', { onChange: put('type') }, DAMAGE_TYPES.map((t) => el('option', { value: t, selected: t.toLowerCase() === h.type.toLowerCase() || null }, t))))); }),
        el('label', { class: 'field' }, el('span', { class: 'eyebrow' }, 'What it is, and how it looks'), el('textarea', { rows: '3', maxlength: '1200', 'data-foe': 'text', onInput: set('text') }, form.text)),
        whoDoes(IDEA) ? el('button', { type: 'button', class: 'act ghost small', 'data-foe': 'ask', onClick: () => ask() }, `Let a model describe it${priceWords(IDEA)}`) : '',
        says, fine('What else it can do comes from the one it is like. Its challenge is counted, not chosen.'));
      rate();
    };
    /** Only on this press. A service outside gets the name, and the book's sentence only when the DM lets services read the books. */
    const ask = async () => {
      if (writingNow()) { toast('The model is still writing', 'warn'); return; }
      const book = near.concat(rules.slice(0, 30));
      const reads = line && (!goesOut(whoDoes(IDEA)) || booksOut());
      const words = `${form.name}, for heroes of level ${level}${reads ? `. The book says: "${line}"` : ''}`;
      await writeAll([{ typed: words, words, from: reads ? 'a sentence of the book' : 'its name',
        ask: { system: 'You help a Dungeon Master with a creature that has no stat block yet. Answer with three lines. "NAME: " and its name as it is given. "LIKE: " and the one from the list that it is most like, exactly as written there. "TEXT: " and in two or three sentences how it looks and how it fights. Give no numbers and no rules.',
          prompt: `THE CREATURE: ${words}\n\nTHE LIST\n${book.map((m) => m.name).join('\n')}` },
        use: async (text) => {
          const idea = readThing(text, 'foe', book);
          if (!idea || /\d/.test(idea.text)) return 0;
          form.text = idea.text;
          if (box.isConnected) draw();
          return 1;
        } }], redraw);
    };
    draw();
    return [box, keep];
  });
}
