/**
 * Charts made of rows: bars from a baseline, and bars that lean one way or
 * the other from zero. One row each for a hero, a faction, a region, a spell.
 *
 * On a phone the name stands over its bar, so a long name keeps its whole
 * length and the bar its whole width. With room, it moves to the side.
 */

import { el } from '../../core/store.js';
import {
  s, txt, frame, fmt, num, clamp, tone, lying, textWidth, fit,
} from './frame.js';
import { editor } from './edit.js';

const rowKey = (r) => String(r.id ?? r.label);

/** The parts of a row the person can move, laid over the picture. */
function controls(key, rows, edit, text, geometry, changed) {
  const layer = el('div', { class: 'chart-over' });
  const kit = rows.map((row, i) => {
    const ed = editor(`${key}/${rowKey(row)}`, {
      row, value: row.value, changed,
      edit: geometry.max ? { ...edit, max: geometry.max(i) } : edit,
      text: (v) => text(v, row),
      toValue: (ev) => geometry.valueAt(ev.clientX - layer.getBoundingClientRect().left, i),
    });
    const track = el('div', { class: 'chart-track' });
    // The mouse may press anywhere along the bar. A finger has to take the
    // handle, or every scroll past a chart would move somebody's hit points.
    track.addEventListener('pointerdown', (ev) => { if (ev.pointerType === 'mouse') ed.grab(ev); });
    layer.append(track, ed.slider, ed.input, ed.word);
    return { ...ed, place() {
      const g = geometry.row(i);
      const x = geometry.at(ed.value(), i);
      Object.assign(track.style, { left: `${g.x}px`, width: `${g.w}px`, top: `${g.mid - 14}px` });
      Object.assign(ed.slider.style, { left: `${x - 22}px`, top: `${g.mid - 22}px` });
      Object.assign(ed.input.style, { top: `${g.inputY}px` });
      Object.assign(ed.word.style, { left: `${g.x}px`, top: `${g.mid + 12}px` });
    } };
  });
  return { layer, kit, place: () => kit.forEach((k) => k.place()) };
}

const TYPED = 78;      // room kept on the right for the typed number

/**
 * Bars, one row each. `max` on a row draws the whole as a paler track (hit
 * points out of their maximum). `ref: {value, label}` marks a usual value.
 * `legend: [{label, colour}]` when the colours mean something.
 */
export function bars({ rows = [], title, unit = '', edit = null, ref = null,
  legend = [], ...o } = {}) {
  let fig;
  let ctl = null;
  const data = rows.map((r) => ({ ...r, value: num(r.value) }));
  const value = (i) => (ctl ? ctl.kit[i].value() : data[i].value);
  const say = (r, v) => fmt(v, unit) + (r.max ? ` / ${fmt(r.max)}` : '');
  const top = () => Math.max(num(edit?.max), num(ref?.value), ...data.map((r, i) => (
    Math.max(num(r.max), value(i)))), 0) || 1;
  // Its own whole for each row, where each has one: 9 of 12 is not a quarter
  // of 38. Otherwise everybody is measured with the same stick.
  const own = data.length > 0 && data.every((r) => num(r.max) > 0);
  const scaleOf = (i) => (own ? num(data[i].max) : top());

  const geo = { x: 0, w: 1, rows: [], row: (i) => geo.rows[i],
    max: (i) => (own ? num(data[i].max) : num(edit.max, 100)),
    at: (v, i) => geo.x + clamp(v / scaleOf(i), 0, 1) * geo.w,
    valueAt: (px, i) => ((px - geo.x) / geo.w) * scaleOf(i) };

  const paint = (w) => {
    const wide = w >= 520;
    const right = edit ? TYPED : 0;
    const widest = Math.max(...data.map((r) => Math.max(textWidth(r.label, 15, 600), textWidth(r.note || '', 13))), 0);
    // A handle standing at nothing needs room on its left.
    const gap = edit ? 24 : 12;
    const x = wide ? Math.min(widest + gap + 2, w * 0.34) : edit ? 11 : 0;
    const tip = wide && !edit ? Math.max(...data.map((r, i) => textWidth(say(r, value(i)), 14, 700))) + 10 : 0;
    const full = w - x - right - tip - (edit ? 8 : 0);
    const pitch = edit ? (wide ? 52 : 68) : wide ? 34 : 46;
    const head = ref ? 20 : 2;
    const thick = 12;
    const marks = [];
    const spots = [];
    geo.x = x; geo.w = full; geo.rows = [];
    data.forEach((r, i) => {
      const y = head + i * pitch;
      const v = value(i);
      const mid = wide ? y + pitch / 2 : y + (edit ? 40 : 30);
      const len = clamp(v / scaleOf(i), 0, 1) * full;
      const colour = tone(r.colour);
      geo.rows.push({ x, w: full, mid, inputY: mid - 20 });
      const said = say(r, v);
      if (wide) {
        marks.push(txt(x - gap, mid + (r.note ? -2 : 5), fit(r.label, x - gap - 2, 15, 600), { anchor: 'end', cls: 'b', size: 15 }));
        if (r.note) marks.push(txt(x - gap, mid + 14, fit(r.note, x - gap - 2, 13), { anchor: 'end', cls: 'm', size: 13 }));
      } else {
        const room = w - (edit ? right : textWidth(said, 14, 700)) - 12;
        const name = fit(r.label, room, 15, 600);
        marks.push(txt(0, y + 18, name, { cls: 'b', size: 15 }));
        const used = textWidth(name, 15, 600) + 8;
        if (r.note && textWidth(r.note, 13) < room - used) marks.push(txt(used, y + 18, r.note, { cls: 'm', size: 13 }));
      }
      if (own) marks.push(s('rect', { x, y: mid - thick / 2, width: full, height: thick, rx: 4, class: 'chart-rest', fill: colour }));
      if (len > 0) marks.push(s('path', { d: lying(x, mid - thick / 2, Math.max(len, 3), thick), fill: colour, class: 'chart-mark' }));
      if (own && v > num(r.max)) {
        // More than the whole: the bar says so rather than leaving the frame.
        marks.push(s('path', { d: `M${x + full - 16} ${mid - 6}l6 6l-6 6M${x + full - 9} ${mid - 6}l6 6l-6 6`, class: 'chart-over-max' }));
      }
      if (!edit) {
        marks.push(wide
          ? txt(own ? x + full + tip : x + len + 8, mid + 5, said, { cls: 'b n', anchor: own ? 'end' : 'start' })
          : txt(w, y + 18, said, { cls: 'b n', anchor: 'end' }));
      }
      spots.push({ x: 0, y: y + 1, w: w - right, h: pitch - 2,
        tip: { title: r.label, rows: [{ value: said, label: r.max ? 'of the whole' : '', colour }], note: r.note } });
    });
    const height = head + data.length * pitch + 2;
    if (wide) marks.unshift(s('line', { x1: x, x2: x, y1: head, y2: height - 2, class: 'chart-axis' }));
    if (ref && !own) {
      const rx = x + (num(ref.value) / top()) * full;
      const label = `${ref.label} ${fmt(ref.value, unit)}`;
      const half = textWidth(label, 13) / 2;
      marks.push(s('line', { x1: rx, x2: rx, y1: head - 2, y2: height - 2, class: 'chart-ref' }),
        txt(clamp(rx, x + half, Math.max(x + half, w - half)), 13, label, { cls: 'm', size: 13, anchor: 'middle' }));
    }
    return { height, marks, spots };
  };

  // A handle means the same on every row, unless the rows bring their own
  // maximum: then each stops at its own.
  if (edit && data.length) {
    ctl = controls(String(o.id || title || 'bars'), data, { min: 0, ...edit },
      (v, r) => say(r, v), geo, () => fig?.refresh());
  }

  fig = frame({ title, ...o }, {
    form: 'bars', none: !data.length, sorry: 'Nothing to compare yet. It fills in as you play.',
    paint, along: 'mark', over: ctl?.layer,
    place: () => ctl?.place(),
    summary: () => data.map((r, i) => `${r.label} ${say(r, value(i))}`).join(', '),
    legend: legend.map((l) => ({ label: l.label, colour: tone(l.colour) })),
    table: () => {
      const notes = data.some((r) => r.note);
      const wholes = data.some((r) => r.max);
      return {
        head: [o.rowHead || 'Name', o.valueHead || (unit && unit !== 'x' ? unit : 'Value'),
          ...(wholes ? ['Out of'] : []), ...(notes ? ['Note'] : [])],
        rows: data.map((r, i) => [r.label, fmt(value(i), unit === 'x' ? 'x' : ''),
          ...(wholes ? [r.max ? fmt(r.max) : ''] : []), ...(notes ? [r.note || ''] : [])]),
      };
    },
  });
  return fig;
}

/**
 * Bars that lean either way from zero: how the factions feel. `ends` names
 * the two sides, so that the direction never has to be guessed. A row's `note`
 * is a word for where it stands. `edit.note(value)` gives the word for where
 * the handle is now, which may be on its way to another.
 */
export function diverging({ rows = [], min = -10, max = 10, title, unit = '',
  edit = null, ends = ['Against you', 'With you'], ...o } = {}) {
  let fig;
  const data = rows.map((r) => ({ ...r, value: num(r.value) }));
  const lo = Math.min(num(edit?.min, min), num(min));
  const hi = Math.max(num(edit?.max, max), num(max));
  const geo = { x: 0, w: 1, rows: [], row: (i) => geo.rows[i],
    at: (v) => geo.x + ((clamp(v, lo, hi) - lo) / (hi - lo)) * geo.w,
    valueAt: (px) => lo + ((px - geo.x) / geo.w) * (hi - lo) };
  const key = String(o.id || title || 'diverging');
  const ctl = edit && data.length ? controls(key, data, { ...edit, min: num(edit.min, lo), max: num(edit.max, hi) },
    (v) => fmt(v, unit, true), geo, () => fig?.refresh()) : null;
  const value = (i) => (ctl ? ctl.kit[i].value() : data[i].value);
  const note = (i) => String((ctl && edit.note ? edit.note(value(i)) : data[i].note) || '');

  const paint = (w) => {
    const wide = w >= 520;
    const right = edit ? TYPED + 8 : 0;
    const widest = Math.max(...data.map((r, i) => Math.max(textWidth(r.label, 15, 600), textWidth(note(i), 13))), 0);
    const pad = 12;
    const x = (wide ? Math.min(widest + 14, w * 0.34) : 0) + pad;
    geo.x = x; geo.w = w - x - right - pad; geo.rows = [];
    const pitch = edit ? (wide ? 52 : 68) : wide ? 36 : 48;
    const head = 22;
    const zero = geo.at(0);
    const marks = [];
    const spots = [];
    const foot = head + data.length * pitch;
    for (const v of [lo, 0, hi]) {
      marks.push(s('line', { x1: geo.at(v), x2: geo.at(v), y1: head, y2: foot + 4, class: v ? 'chart-grid' : 'chart-axis' }),
        txt(geo.at(v), foot + 19, fmt(v, '', true), { cls: 'm n', size: 13, anchor: 'middle' }));
    }
    const half = geo.w / 2 - 16;
    marks.push(txt(geo.at(lo) - pad, 14, `← ${fit(ends[0], half, 13)}`, { cls: 'm', size: 13 }),
      txt(geo.at(hi) + pad, 14, `${fit(ends[1], half, 13)} →`, { cls: 'm', size: 13, anchor: 'end' }));
    data.forEach((r, i) => {
      const v = value(i);
      const y = head + i * pitch;
      const mid = wide ? y + pitch / 2 : y + (edit ? 42 : 34);
      geo.rows.push({ x, w: geo.w, mid, inputY: mid - 20 });
      const colour = tone(r.colour);
      const said = fmt(v, unit, true);
      const word = note(i);
      if (wide) {
        marks.push(txt(x - pad - 10, mid + (word ? -2 : 5), fit(r.label, x - pad - 12, 15, 600), { anchor: 'end', cls: 'b', size: 15 }));
        if (word) marks.push(txt(x - pad - 10, mid + 14, fit(word, x - pad - 12, 13), { anchor: 'end', cls: 'm', size: 13 }));
      } else {
        // The word keeps its room, and a long name gives way to it.
        const room = w - right - (edit ? 0 : textWidth(said, 14, 700) + 12);
        const name = fit(r.label, room - (word ? textWidth(word, 13) + 8 : 0), 15, 600);
        marks.push(txt(0, y + 20, name, { cls: 'b', size: 15 }));
        if (word) marks.push(txt(textWidth(name, 15, 600) + 8, y + 20, word, { cls: 'm', size: 13 }));
      }
      marks.push(s('line', { x1: geo.at(lo), x2: geo.at(hi), y1: mid, y2: mid, class: 'chart-grid' }));
      const len = geo.at(v) - zero;
      if (v) marks.push(s('path', { d: lying(zero, mid - 6, len, 12), fill: colour, class: 'chart-mark' }));
      else marks.push(s('circle', { cx: zero, cy: mid, r: 5, fill: colour, class: 'chart-dot' }));
      if (!edit) {
        const inside = geo.at(v) + (v < 0 ? -1 : 1) * (textWidth(said, 14, 700) + 10);
        const room = inside > x - pad && inside < w;
        if (!wide) marks.push(txt(w, y + 20, said, { cls: 'b n', anchor: 'end' }));
        else if (room) marks.push(txt(geo.at(v) + (v < 0 ? -8 : 8), mid + 5, said, { cls: 'b n halo', anchor: v < 0 ? 'end' : 'start' }));
        else marks.push(txt(zero + (v < 0 ? 8 : -8), mid + 5, said, { cls: 'b n halo', anchor: v < 0 ? 'start' : 'end' }));
      }
      spots.push({ x: 0, y: y + 1, w: w - right, h: pitch - 2,
        tip: { title: r.label, note: word,
          rows: [{ value: said, label: v < 0 ? ends[0] : v > 0 ? ends[1] : 'Neither way', colour }] } });
    });
    return { height: foot + 24, marks, spots };
  };

  fig = frame({ title, ...o }, {
    form: 'diverging', none: !data.length, sorry: 'Nobody has taken a side yet.',
    paint, over: ctl?.layer, place: () => ctl?.place(),
    summary: () => data.map((r, i) => `${r.label} ${fmt(value(i), unit, true)}${note(i) ? `, ${note(i)}` : ''}`).join('; '),
    table: () => {
      const words = data.some((r, i) => note(i));
      return { head: [o.rowHead || 'Name', o.valueHead || 'Standing', ...(words ? [o.noteHead || 'Note'] : [])],
        rows: data.map((r, i) => [r.label, fmt(value(i), '', true), ...(words ? [note(i)] : [])]) };
    },
  });
  return fig;
}
