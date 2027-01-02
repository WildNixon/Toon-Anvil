/**
 * "Sizes and places" in the map room: how large each room is and where things stand, as the book says it, for the DM to
 * sign off. core/lay.js reads it. Nothing moves on the map before a row is kept, and every row can go back.
 */

import { el, toast } from '../../core/store.js';
import { FEET, PLACES, WALLS } from '../../core/living-map.js';
import { dropRow, isStale, isWhole, keepAll, keepRow, layAsk, markOfPage, refuseRow, rowWords, rowsOf, turned } from '../../core/lay.js';
import { btn, fine, pick } from './screen-parts.js';
import { priceWords, whoDoes } from './screen-model.js';
import { JOB, askLay, askingNow } from './lay-ask.js';

const SIZES = [[20, 20], [30, 30], [60, 40], [90, 60]];
let editing = null;        // the key of the row that is changed by hand

/** `it`: { page, map, keep(change), write(page, change), redraw }. `keep` changes page.run.lay. */
export function layTab({ page, map, keep, write, redraw, again = null }) {
  const rows = rowsOf(page, map);
  const of = markOfPage(page);
  const ready = rows.filter((r) => isWhole(r) && r.words);
  const put = (change) => { editing = null; keep(change); };
  const set = (row, value) => put((lay) => keepRow(lay, row, of, value));

  const from = (row) => (row.kept?.from === 'dm' ? 'You set it.' : row.words ? `${row.said && row.by !== 'app' ? `Found by ${row.by}. ` : ''}The book: \u201c${row.words}\u201d`
    : row.kept ? 'It was read from a sentence that is not on the page any more.' : 'The book gives no size.');

  /** What the DM sets by hand. */
  const form = (row) => {
    const now = row.kept || row.said || {};
    if (row.kind === 'room') {
      const size = (key, label, value) => el('label', {}, label, el('input', { type: 'number', min: FEET[0], max: FEET[1], step: 5, value: value ?? '', 'data-keep': `mr:lay:${key}:${row.key}` }));
      const [w, h] = [size('w', 'Feet across', now.w), size('h', 'Feet down', now.h)];
      const round = el('input', { type: 'checkbox', checked: now.shape === 'round' || null });
      return el('form', { class: 'mr-form mr-lay-form', onSubmit: (e) => {
        e.preventDefault();
        const [a, b] = [w, h].map((f) => Number(f.querySelector('input').value));
        if (![a, b].every((n) => Number.isInteger(n) && n >= FEET[0] && n <= FEET[1])) { toast(`Type both sides in feet, from ${FEET[0]} to ${FEET[1]}.`, 'warn'); return; }
        set(row, { w: a, h: b, shape: round.checked ? 'round' : 'square' });
      } }, w, h, el('label', { class: 'mr-check' }, round, 'Round'), el('div', { class: 'btnrow' }, el('button', { type: 'submit', class: 'act small' }, 'Set it'), btn('Not now', () => { editing = null; redraw(); })));
    }
    if (row.kind === 'thing') return pick(`mr:lay:place:${row.key}`, 'Where it stands', [['', 'Pick one'], ...Object.entries(PLACES).map(([id, [words]]) => [id, words])], now.place || '', (v) => v && set(row, { place: v }));
    if (row.kind === 'join') return pick(`mr:lay:wall:${row.key}`, 'Through which wall', WALLS.map((w) => [w, w]), now.wall, (v) => set(row, { a: now.a, b: now.b, wall: v }));
    return pick('mr:lay:fight', 'Who is surprised', [['party', 'The party'], ['foes', 'The foes'], ['nobody', 'Nobody']], now.surprised, (v) => set(row, { surprised: v }));
  };
  const change = (row) => btn(row.kept || row.said ? 'Change' : 'Type it', () => { editing = editing === row.key ? null : row.key; redraw(); }, { keep: `mr:lay:edit:${row.key}`, pressed: editing === row.key, name: `${row.kept || row.said ? 'Change' : 'Type it'}: ${row.name || 'the place'}` });

  const line = (row) => {
    const name = row.name || (row.kind === 'room' ? 'The place' : 'Somebody');
    const value = row.kept || row.said;
    const waits = Boolean(row.said);
    return el('li', { class: `mr-lay${waits ? ' is-waiting' : ''}${row.kept ? ' is-kept' : ''}`, 'data-row': row.key },
      el('p', {}, el('strong', {}, name), value ? `: ${rowWords(row.kind, value)}.` : '.'), el('p', { class: 'muted fine' }, from(row)),
      el('div', { class: 'btnrow' },
        isWhole(row) ? btn('Keep', () => put((lay) => keepRow(lay, row, of)), { kind: 'small', keep: `mr:lay:keep:${row.key}`, name: `Keep: ${name}, ${rowWords(row.kind, value)}` }) : null,
        row.kind === 'room' && !row.kept && !isWhole(row) ? SIZES.map(([w, h]) => btn(`${w} by ${h}`, () => set(row, { w, h, shape: 'square' }), { keep: `mr:lay:${w}x${h}:${row.key}`, name: `${name}: ${w} by ${h} feet` })) : null,
        row.kind === 'room' && row.kept && row.kept.w !== row.kept.h ? btn('Turn it', () => put((lay) => keepRow(lay, row, of, turned(row.kept))), { keep: `mr:lay:turn:${row.key}`, name: `Turn it: ${name}` }) : null,
        change(row),
        waits ? btn(row.kind === 'room' ? 'Not so' : 'Not there', () => put((lay) => refuseRow(lay, row)), { keep: `mr:lay:no:${row.key}`, name: `Not so: ${name}` }) : null,
        row.kept ? btn('Back to how it was', () => put((lay) => dropRow(lay, row)), { keep: `mr:lay:back:${row.key}`, name: `Back to how it was: ${name}` }) : null),
      editing === row.key ? form(row) : null);
  };
  const part = (name, kind) => { const all = rows.filter((r) => r.kind === kind); return all.length ? [el('h3', {}, name), el('ul', { class: 'mr-lays' }, all.map(line))] : null; };

  const open = layAsk(page, map);
  const who = whoDoes(JOB);
  const busy = askingNow();
  const lay = page.run?.lay;
  // The spots of the rooms are work of their own, and stay.
  const less = (was) => { const { at, edge, more, scan } = was || {}; return scan ? { v: 1, no: [], at, edge, more, scan } : null; };
  return [again && map.rooms.length > 1 ? el('div', { class: 'btnrow' }, btn(lay?.scan ? 'Change where the rooms are' : 'Draw this map again', again, { kind: 'small', keep: 'mr:lay:again' })) : null,
    again && map.rooms.length > 1 ? fine('With the map of the book beside it: press where each room is, and the app draws its own.') : null,
    fine('A room with a size is drawn in its true feet, and a fight in it is laid on those squares. Nothing changes before you keep it.'),
    isStale(page) ? el('div', { class: 'strip' }, el('span', { class: 'grow' }, 'The scene has changed since this was read. What you kept stays until you change it.'), btn('It is still right', () => put((was) => ({ ...was, of })), { keep: 'mr:lay:still' })) : null,
    ready.length > 1 ? el('div', { class: 'btnrow' }, btn(`Keep all the book says (${ready.length})`, () => put((was) => keepAll(was, rows, of)), { kind: 'small', keep: 'mr:lay:all' })) : null,
    part(map.rooms.length > 1 ? 'Rooms' : 'The place', 'room'), part('What stands there', 'thing'), part('Ways between rooms', 'join'), part('The fight here', 'fight'),
    el('h3', {}, 'What the app did not find'),
    busy ? el('p', { class: 'fine', role: 'status' }, 'The model reads the scene...')
      : !open ? fine('There is nothing left to ask a model.')
        : page.layIdea?.of === of ? [fine(`${page.layIdea.made?.label || 'A model'} has read this scene. What it found stands above.`), btn('Ask again', () => askLay(page, map, { write, redraw }), { keep: 'mr:lay:ask' })]
          : who ? [fine('A model can look for where the rest stands. It picks from a list and points at the sentence. It is not asked for sizes.'),
            el('div', { class: 'btnrow' }, btn(`Ask a model about the rest${priceWords(JOB)}`, () => askLay(page, map, { write, redraw }), { kind: 'small', keep: 'mr:lay:ask' }))]
            : fine('A model could look for the rest. Nobody is set up who may read your book: start Ollama on this computer, or let a service read parts of your books in Settings, under Helpers.'),
    lay && (Object.keys(lay.rooms || {}).length || Object.keys(lay.things || {}).length || lay.joins?.length || lay.no?.length || lay.fight)
      ? el('div', { class: 'btnrow' }, btn('Forget all of it', () => put(less), { keep: 'mr:lay:forget', name: 'Forget all sizes and places of this scene' })) : null].flat(2).filter(Boolean);
}
