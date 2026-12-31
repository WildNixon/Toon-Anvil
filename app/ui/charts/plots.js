/**
 * Charts with two axes' worth of room: lines over the days, columns side by
 * side, and how the d20s landed. One scale each, always.
 */

import {
  s, txt, frame, fmt, num, clamp, tone, slot, column, lying, textWidth, fit, ticks,
} from './frame.js';

const AXIS = 13;
const DASHES = ['2 5', '10 5', '5 5'];

/** Hairlines across, with a round number at the end of each. */
function gridOf(marks, at, list, x0, x1, unit) {
  for (const v of list) {
    marks.push(s('line', { x1: x0, x2: x1, y1: at(v), y2: at(v), class: v ? 'chart-grid' : 'chart-axis' }),
      txt(x0 - 8, at(v) + 4, fmt(v, unit === 'x' ? 'x' : ''), { cls: 'm n', size: AXIS, anchor: 'end' }));
  }
}

const gutter = (list, unit) => Math.max(...list.map((v) => (
  textWidth(fmt(v, unit === 'x' ? 'x' : ''), AXIS)))) + 13;

/**
 * Lines. `step` draws a value that holds until somebody changes it, such as a
 * standing; without it the points are joined. `refY` with `refLabel` is a
 * dashed line of reference. Points are { x, y, note }. What comes after
 * `guessFrom` is worked out and not measured, and is drawn in dashes.
 */
export function lines({ series = [], title, xLabel = '', unit = '', refY = null,
  refLabel = '', yMin = null, yMax = null, step = false, signed = false, guessFrom = null, ...o } = {}) {
  const data = series.map((q, i) => ({ label: String(q.label ?? ''), colour: tone(q.colour, i),
    // Past the six colours the lines are grey, and told apart by their dashes.
    dash: !q.colour && i > 5 ? DASHES[(i - 6) % 3] : null,
    points: (q.points || []).filter((p) => Number.isFinite(p?.x) && Number.isFinite(p?.y))
      .sort((a, b) => a.x - b.x) })).filter((q) => q.points.length);
  const xs = [...new Set(data.flatMap((q) => q.points.map((p) => p.x)))].sort((a, b) => a - b);
  const ys = data.flatMap((q) => q.points.map((p) => p.y));
  if (refY !== null) ys.push(num(refY));
  const xName = (x) => (xLabel ? `${xLabel} ${fmt(x)}` : fmt(x));
  /** What a series read at x: its own point, or for a step what still held. */
  const read = (q, x) => {
    const own = q.points.filter((p) => p.x === x).at(-1);
    if (own || !step) return own;
    return q.points.filter((p) => p.x < x).at(-1);
  };

  const paint = (w) => {
    // One value alone is measured from nothing; it has no range of its own.
    const flat = Math.min(...ys) === Math.max(...ys) ? [0] : [];
    const list = ticks(yMin ?? Math.min(...ys, ...flat), yMax ?? Math.max(...ys, ...flat), 4)
      .filter((v) => (yMin === null || v >= yMin) && (yMax === null || v <= yMax));
    const lo = yMin ?? list[0];
    const hi = Math.max(yMax ?? list.at(-1), lo + 1e-9);
    const left = gutter(list, unit);
    const height = w < 520 ? 210 : 240;
    const top = refLabel ? 34 : 14;
    const base = height - 26;
    const ends = data.map((q) => q.points.at(-1));
    const Y = (v) => base - ((clamp(v, lo, hi) - lo) / (hi - lo)) * (base - top);
    // Names at the ends of the lines, when there are few and they stand apart.
    const order = ends.map((p) => Y(p.y)).sort((a, b) => a - b);
    const apart = order.every((y, i) => !i || y - order[i - 1] >= 17);
    const named = data.length > 1 && data.length <= 4 && apart
      && data.every((q) => q.points.at(-1).x === xs.at(-1));
    const nameOf = (q) => fit(q.label, w * 0.32 - 14, 13, 600);
    const right = named ? Math.max(...data.map((q) => textWidth(nameOf(q), 13, 600))) + 14
      : textWidth(fmt(ends[0].y, unit, signed), 13, 700) + 14;
    const x0 = left;
    const x1 = w - right;
    const one = xs.length === 1;
    const X = (x) => (one ? (x0 + x1) / 2 : x0 + 6 + ((x - xs[0]) / (xs.at(-1) - xs[0])) * (x1 - x0 - 6));
    const marks = [];
    gridOf(marks, Y, list, x0, x1, unit);

    const shown = one ? xs : ticks(xs[0], xs.at(-1), w < 520 ? 4 : 7, true).filter((v) => v >= xs[0] && v <= xs.at(-1));
    let free = -Infinity;
    shown.forEach((v, i) => {
      const word = i ? fmt(v) : xName(v);
      const wide = textWidth(word, AXIS);
      const cx = clamp(X(v), x0 + wide / 2 - 6, w - wide / 2);
      if (cx - wide / 2 < free) return;
      free = cx + wide / 2 + 10;
      marks.push(txt(cx, height - 7, word, { cls: 'm n', size: AXIS, anchor: 'middle' }));
    });
    if (refY !== null) {
      marks.push(s('line', { x1: x0, x2: x1, y1: Y(refY), y2: Y(refY), class: 'chart-ref' }));
    }
    for (const q of data) {
      const way = (points) => points.map((p, i) => {
        if (!i) return `M${X(p.x)} ${Y(p.y)}`;
        return step ? `H${X(p.x)}V${Y(p.y)}` : `L${X(p.x)} ${Y(p.y)}`;
      }).join('');
      const d = way(guessFrom === null ? q.points : q.points.filter((p) => p.x <= guessFrom));
      if (guessFrom !== null) {
        const guess = way(q.points.filter((p) => p.x >= guessFrom));
        if (guess) marks.push(s('path', { d: guess, stroke: q.colour, class: 'chart-line', 'stroke-dasharray': '6 5' }));
      }
      if (data.length === 1 && !step && guessFrom === null && q.points.length > 1) {
        marks.push(s('path', { d: `${d}V${base}H${X(q.points[0].x)}Z`, fill: q.colour, class: 'chart-wash-area' }));
      }
      if (d) marks.push(s('path', { d, stroke: q.colour, class: 'chart-line', 'stroke-dasharray': q.dash }));
      if (q.points.length <= 12) {
        q.points.slice(0, -1).forEach((p) => marks.push(s('circle', { cx: X(p.x), cy: Y(p.y), r: 3, fill: q.colour })));
      }
    }
    if (refY !== null && refLabel) marks.push(txt(w, 13, `- - ${fit(refLabel, w - 30, 13)}`, { cls: 'm', size: 13, anchor: 'end' }));
    data.forEach((q) => {
      const p = q.points.at(-1);
      marks.push(s('circle', { cx: X(p.x), cy: Y(p.y), r: 5, fill: q.colour, class: 'chart-dot' }));
      if (named) marks.push(txt(X(p.x) + 10, Y(p.y) + 4, nameOf(q), { cls: 'b', size: 13 }));
      else if (data.length === 1) marks.push(txt(X(p.x) + 9, Y(p.y) + 5, fmt(p.y, unit, signed), { cls: 'b n', size: 13 }));
    });
    const spots = xs.map((x) => {
      const got = data.map((q) => ({ q, p: read(q, x) })).filter((r) => r.p);
      return { x: X(x) - 1, y: top, w: 2, h: base - top, tip: { title: xName(x),
        rows: got.map(({ q, p }) => ({ value: fmt(p.y, unit, signed), label: q.label, colour: q.colour })),
        note: [...new Set(got.map(({ p }) => (p.x === x ? p.note : '')).filter(Boolean))].join('. ') } };
    });
    return { height, marks, spots };
  };

  return frame({ title, ...o }, {
    form: 'lines', none: !data.length, sorry: 'No readings yet. The line starts with the first one.',
    paint, along: 'x',
    summary: data.map((q) => `${q.label} now ${fmt(q.points.at(-1)?.y, unit, signed)}`).join(', '),
    legend: data.map((q) => ({ label: q.label, colour: q.colour,
      kind: q.dash ? `line dash-${DASHES.indexOf(q.dash)}` : 'line' })),
    table: () => ({ head: [xLabel || 'When', ...data.map((q) => q.label)],
      rows: xs.map((x) => [fmt(x), ...data.map((q) => {
        const p = read(q, x);
        return p ? fmt(p.y, unit === 'x' ? 'x' : '', signed) : '';
      })]) }),
  });
}

/**
 * Columns: `groups` along the bottom (names, or { label }), and one `values`
 * list per series in the same order. `ordered` says the groups are days or
 * nights, in time; otherwise, when their names would not fit underneath, the
 * whole chart lies on its side and the names get a line each.
 */
export function columns({ groups = [], series = [], title, unit = '', stacked = false,
  ordered = false, ...o } = {}) {
  const names = groups.map((g) => String(g?.label ?? g));
  const data = series.map((q, i) => ({ label: String(q.label ?? ''), colour: tone(q.colour, i),
    values: names.map((_, j) => Math.max(0, num(q.values?.[j]))) }));
  const sums = names.map((_, j) => data.reduce((n, q) => n + q.values[j], 0));
  const most = Math.max(...(stacked ? sums : data.flatMap((q) => q.values)), 0);
  const whole = data.every((q) => q.values.every(Number.isInteger));
  const tipOf = (j) => ({ title: names[j], note: groups[j]?.note, rows: [
    ...data.map((q) => ({ value: fmt(q.values[j], unit), label: q.label, colour: q.colour })),
    ...(stacked && data.length > 1 ? [{ value: fmt(sums[j], unit), label: 'in all' }] : [])] });

  const upright = (w) => {
    const list = ticks(0, most || 1, 4, whole);
    const hi = list.at(-1);
    const left = gutter(list, unit);
    const height = w < 520 ? 220 : 240;
    const top = 20;
    const base = height - 26;
    const across = stacked ? 1 : data.length;
    // A bar needs 3 px and its gap. Past that, the newest days are drawn and
    // the rest are in the table.
    const holds = Math.max(1, Math.floor((w - left) / (across * 5 + 4)));
    const from = Math.max(0, names.length - holds);
    const count = names.length - from;
    const cell = (w - left) / count;
    const bar = clamp((cell * 0.72) / across - 2, 3, 24);
    const Y = (v) => base - (v / hi) * (base - top);
    const marks = [];
    const spots = [];
    gridOf(marks, Y, list, left, w, unit);
    let free = -Infinity;
    // Work out which names fit from the newest backwards: today matters most.
    const labels = [];
    for (let j = names.length - 1; j >= from; j -= 1) {
      const wide = textWidth(names[j], AXIS);
      const cx = clamp(left + (j - from + 0.5) * cell, left + wide / 2 - 6, w - wide / 2);
      if (free === -Infinity || cx + wide / 2 + 8 <= free) {
        labels.push(txt(cx, height - 7, names[j], { cls: 'm n', size: AXIS, anchor: 'middle' }));
        free = cx - wide / 2;
      }
    }
    for (let j = from; j < names.length; j += 1) {
      const cx = left + (j - from + 0.5) * cell;
      const start = cx - (across * (bar + 2) - 2) / 2;
      let foot = 0;
      const last = data.map((q) => q.values[j] > 0).lastIndexOf(true);
      data.forEach((q, i) => {
        const v = q.values[j];
        if (!v) return;
        const x = start + (stacked ? 0 : i * (bar + 2));
        const y0 = Y(foot);
        const y1 = Y(foot + v);
        const gap = stacked && foot ? 2 : 0;
        marks.push(s('path', { d: column(x, y1, bar, Math.max(1, y0 - y1 - gap), stacked && i !== last ? 0 : 4),
          fill: q.colour, class: 'chart-mark' }));
        if (stacked) foot += v;
        else if (data.length === 1 && cell > textWidth(fmt(v), 13, 700) + 4) {
          marks.push(txt(cx, y1 - 6, fmt(v), { cls: 'b n', size: 13, anchor: 'middle' }));
        }
      });
      spots.push({ x: left + (j - from) * cell, y: top - 6, w: cell, h: base - top + 6, tip: tipOf(j) });
    }
    if (from) marks.push(txt(left + 4, 12, `The newest ${count} of ${names.length}`, { cls: 'm', size: 13 }));
    return { height, marks: [...marks, ...labels], spots };
  };

  const onItsSide = (w) => {
    const right = Math.max(...data.flatMap((q) => q.values).map((v) => textWidth(fmt(v, unit), 13, 700)),
      ...(stacked ? sums.map((v) => textWidth(fmt(v, unit), 13, 700)) : [0])) + 10;
    const wide = w >= 520;
    const x = wide ? Math.min(Math.max(...names.map((n) => textWidth(n, 15, 600))) + 14, w * 0.34) : 0;
    const across = stacked ? 1 : data.length;
    const thick = 10;
    const block = across * (thick + 4);
    const pitch = block + (wide ? 16 : 36);
    const room = w - x - right;
    const marks = [];
    const spots = [];
    names.forEach((name, j) => {
      const y = j * pitch + 4;
      const y0 = wide ? y + 8 : y + 26;
      if (wide) marks.push(txt(x - 12, y0 + block / 2 + 3, fit(name, x - 14, 15, 600), { cls: 'b', size: 15, anchor: 'end' }));
      else marks.push(txt(0, y + 18, fit(name, w, 15, 600), { cls: 'b', size: 15 }));
      marks.push(s('line', { x1: x, x2: x, y1: y0 - 2, y2: y0 + block, class: 'chart-axis' }));
      let foot = 0;
      const last = data.map((q) => q.values[j] > 0).lastIndexOf(true);
      data.forEach((q, i) => {
        const v = q.values[j];
        const at = y0 + (stacked ? 0 : i * (thick + 4));
        const len = (v / (most || 1)) * room;
        const px = x + (foot / (most || 1)) * room + (foot ? 2 : 0);
        if (v) {
          marks.push(s('path', { d: lying(px, at, Math.max(2, len - (foot ? 2 : 0)), thick, stacked && i !== last ? 0 : 4),
            fill: q.colour, class: 'chart-mark' }));
        }
        if (stacked) foot += v;
        else marks.push(txt(x + len + 7, at + 10, fmt(v, unit), { cls: v ? 'b n' : 'm n', size: 13 }));
      });
      if (stacked) marks.push(txt(x + (foot / (most || 1)) * room + 7, y0 + 10, fmt(sums[j], unit), { cls: 'b n', size: 13 }));
      spots.push({ x: 0, y, w, h: pitch - 4, tip: tipOf(j) });
    });
    return { height: names.length * pitch + 4, marks, spots };
  };

  const fits = (w) => names.length * (Math.max(...names.map((n) => textWidth(n, AXIS))) + 14) < w - 40;
  return frame({ title, ...o }, {
    form: 'columns', none: !names.length || !data.length || !most,
    sorry: 'Nothing to count yet. It fills in as you play.',
    paint: (w) => (ordered || fits(w) ? upright(w) : onItsSide(w)),
    summary: data.map((q) => `${q.label} ${fmt(q.values.reduce((a, b) => a + b, 0), unit)} in all`).join(', '),
    legend: data.map((q) => ({ label: q.label, colour: q.colour })),
    table: () => ({ head: [o.rowHead || '', ...data.map((q) => (unit ? `${q.label} (${unit})` : q.label))],
      rows: names.map((n, j) => [n, ...data.map((q) => fmt(q.values[j]))]) }),
  });
}

/**
 * How the d20s landed. `counts` is twenty numbers, face 1 first; `expected`
 * is what each face would get from an even die.
 */
export function histogram({ counts = [], expected = 0, title, ...o } = {}) {
  const got = (Array.isArray(counts) ? counts : []).map((n) => Math.max(0, num(n)));
  const all = got.reduce((a, b) => a + b, 0);
  const last = got.length;
  const colour = (face) => (face === 1 ? slot(1) : face === last ? slot(3) : slot(0));
  const paint = (w) => {
    const list = ticks(0, Math.max(...got, expected, 1), 3, true);
    const hi = list.at(-1);
    const left = gutter(list, '');
    const height = w < 520 ? 200 : 230;
    const top = 40;
    const base = height - 26;
    const Y = (v) => base - (v / hi) * (base - top);
    const cell = (w - left - 4) / last;
    const bar = Math.min(24, cell - 2);
    const marks = [];
    gridOf(marks, Y, list, left, w, '');
    const spots = got.map((n, i) => {
      const face = i + 1;
      const x = left + i * cell + (cell - bar) / 2;
      const ends = face === 1 || face === last;
      if (n) marks.push(s('path', { d: column(x, Y(n), bar, base - Y(n)), fill: colour(face), class: 'chart-mark' }));
      if (ends || face % 5 === 0 || cell > 26) {
        marks.push(txt(x + bar / 2, height - 7, String(face), { cls: ends ? 'b n' : 'm n', size: ends ? 15 : AXIS, anchor: 'middle' }));
      }
      if (ends && n && textWidth(fmt(n), 13, 700) < cell + 12) {
        const half = textWidth(fmt(n), 13, 700) / 2;
        marks.push(txt(clamp(x + bar / 2, left + half + 2, w - half), Y(n) - 6, fmt(n), { cls: 'b n halo', size: 13, anchor: 'middle' }));
      }
      return { x: left + i * cell, y: top, w: cell, h: base - top, tip: { title: `Rolled a ${face}`,
        rows: [{ value: `${fmt(n)} ${n === 1 ? 'time' : 'times'}`, label: '', colour: colour(face) }],
        note: expected ? `An even die: ${fmt(+expected.toFixed(1))}` : '' } };
    });
    if (expected) {
      marks.push(s('line', { x1: left, x2: w, y1: Y(expected), y2: Y(expected), class: 'chart-ref' }),
        txt(w, 13, `- - an even die: ${fmt(+expected.toFixed(1))} each`, { cls: 'm', size: 13, anchor: 'end' }));
    }
    return { height, marks, spots };
  };
  return frame({ title, ...o }, {
    form: 'histogram', none: !all, sorry: 'No d20s on the record yet. Roll one and it lands here.',
    paint,
    summary: `${all} dice. ${got[0] || 0} landed on 1 and ${got[last - 1] || 0} on ${last}`,
    table: () => ({ head: ['Face', 'Times', 'Even die'],
      rows: got.map((n, i) => [String(i + 1), fmt(n), fmt(+num(expected).toFixed(1))]) }),
  });
}
