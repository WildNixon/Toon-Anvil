/**
 * Charts that look like things on the table: a flask of hit points, cut
 * stones for what a hero can spend, a clock, a fight's gauge, and the six
 * abilities as one shape. The drawing is the reading: the liquid stands at
 * the level, and a spent stone goes dark.
 */

import { el } from '../../core/store.js';
import {
  s, txt, frame, fmt, num, clamp, tone, keepFocus,
} from './frame.js';
import { editor } from './edit.js';

let serial = 0;
const uid = (what) => `ta-${what}-${(serial += 1)}`;
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ------------------------------------------------------------------ */
/* the flask                                                           */
/* ------------------------------------------------------------------ */

/** The words the table uses for how hurt someone looks (hp_band), and one more. */
export function hurt(value, max) {
  const of = max > 0 ? value / max : 1;
  if (value <= 0) return { word: 'Down', status: 'bad' };
  if (of <= 0.25) return { word: 'Badly hurt', status: 'bad' };
  if (of <= 0.5) return { word: 'Bloodied', status: 'warn' };
  return of < 1 ? { word: 'Hurt', status: 'good' } : { word: 'Unhurt', status: 'good' };
}

const GLASS = 'M50 20V46C50 50 47 53 43 55A44 44 0 1 0 77 55C73 53 70 50 70 46V20Z';
const FLOOR = 139.6;
const BRIM = 58;
const WAVE = `M-40 0${'q10 -3.4 20 0t20 0'.repeat(4)}V110H-40Z`;
const levels = new Map();

function vessel(key, value, max, temp) {
  const clip = uid('glass');
  const height = (of) => FLOOR - of * (FLOOR - BRIM);
  const of = max > 0 ? clamp(value / max, 0, 1) : 0;
  const to = { main: height(of),
    temp: Math.max(24, height(of) - (max > 0 ? temp / max : 0) * (FLOOR - BRIM)) };
  const liquid = (y, cls) => {
    const g = s('g', { class: `flask-level ${cls}` }, s('path', { d: WAVE }));
    g.style.transform = `translateY(${y}px)`;
    return g;
  };
  // From where it stood when this flask was last drawn, so a hit is seen.
  const was = levels.get(key);
  const go = was && !still() ? was : to;
  const main = liquid(go.main, `is-${hurt(value, max).status}`);
  const over = temp > 0 ? liquid(go.temp, 'is-temp') : null;
  main.append(...[[42, 34, 2.4], [70, 22, 3.2], [56, 52, 2], [80, 44, 2.2], [48, 16, 1.6]]
    .map(([x, y, r]) => s('circle', { cx: x, cy: y, r, class: 'flask-bubble' })),
  s('path', { d: 'M18 3.5H102', class: 'flask-surface' }));
  if (key) levels.set(key, to);
  if (go !== to) {
    requestAnimationFrame(() => requestAnimationFrame(() => {
      main.style.transform = `translateY(${to.main}px)`;
      if (over) over.style.transform = `translateY(${to.temp}px)`;
    }));
  }
  return s('svg', { viewBox: '8 0 104 148', class: 'flask-glass', 'aria-hidden': 'true' },
    s('defs', {}, s('clipPath', { id: clip }, s('path', { d: GLASS }))),
    s('ellipse', { cx: 60, cy: 142, rx: 34, ry: 4, class: 'flask-shadow' }),
    s('path', { d: GLASS, class: 'flask-body' }),
    s('g', { 'clip-path': `url(#${clip})` }, over, of > 0 ? main : null),
    // Marks cut in the glass at each quarter, the half a little longer.
    [0.25, 0.5, 0.75].map((q) => {
      const edge = 60 + Math.sqrt(Math.max(0, 44 ** 2 - (height(q) - 95.6) ** 2));
      return s('path', { d: `M${edge - 3} ${height(q)}h${q === 0.5 ? -15 : -9}`, class: 'flask-mark' });
    }),
    s('path', { d: 'M27 76A38 38 0 0 0 30 120', class: 'flask-shine' }),
    s('path', { d: 'M36 66l3 -2.6', class: 'flask-shine' }),
    s('path', { d: 'M54 27V44', class: 'flask-shine thin' }),
    s('path', { d: GLASS, class: 'flask-line' }),
    s('path', { d: 'M53 6h14l1.5 15h-17z', class: 'flask-cork' }),
    s('path', { d: 'M56 9.5h3M62 13h3.4M56.5 16h2', class: 'flask-grain' }),
    s('rect', { x: 46, y: 19, width: 28, height: 6, rx: 3, class: 'flask-lip' }));
}

function flaskOf(key, { value, max, temp = 0, label }) {
  const [v, m, t] = [num(value), num(max), Math.max(0, num(temp))];
  const { word, status } = hurt(v, m);
  return el('div', { class: 'flask' }, vessel(key, v, m, t), el('div', { class: 'flask-words' },
    label ? el('div', { class: 'flask-name' }, label) : '',
    el('div', { class: 'flask-number' }, el('strong', {}, fmt(v)), ` / ${fmt(m)}`),
    el('div', { class: `flask-state is-${status}` }, word),
    t ? el('div', { class: 'flask-temp' }, `+${fmt(t)} temporary`) : ''));
}

const hpTable = (items) => ({ head: ['Name', 'Hit points', 'Out of', 'Temporary'],
  rows: items.map((r) => [r.label || 'Hit points', fmt(r.value), fmt(r.max), fmt(num(r.temp))]) });
const hpWords = (r) => `${r.label ? `${r.label} ` : ''}${fmt(r.value)} of ${fmt(r.max)} hit points, ${
  hurt(num(r.value), num(r.max)).word.toLowerCase()}${num(r.temp) ? `, ${fmt(r.temp)} temporary` : ''}`;

/** One hero's hit points. Give it an `id` and the level pours when it changes. */
export function flask({ value, max, temp = 0, title = 'Hit points', ...o } = {}) {
  return frame({ title, ...o }, {
    form: 'flask', none: !(num(max) > 0), sorry: 'No hit points yet. Finish the build and the flask fills.',
    body: el('div', { class: 'flask-row is-one' }, flaskOf(o.id, { value, max, temp })),
    summary: hpWords({ value, max, temp }), table: () => hpTable([{ value, max, temp }]),
  });
}

/** The party side by side: items are { id, label, value, max, temp }. */
export function flasks({ items = [], title = 'The party', ...o } = {}) {
  return frame({ title, ...o }, {
    form: 'flasks', none: !items.length, sorry: 'No heroes here yet. Each one brings a flask.',
    body: el('div', { class: 'flask-row' }, items.map((r) => flaskOf(r.id && `${o.id || title}/${r.id}`, r))),
    summary: items.map(hpWords).join('. '), table: () => hpTable(items),
  });
}

/* ------------------------------------------------------------------ */
/* gems                                                                */
/* ------------------------------------------------------------------ */

const ring = (n, r, turn = 0) => Array.from({ length: n }, (_, i) => {
  const a = turn + (i * 2 * Math.PI) / n;
  return [15 + r * Math.sin(a), 15 - r * Math.cos(a)];
});

/** Outlines of the cuts. A resource keeps its own, so colour is never alone. */
const CUTS = [
  ring(8, 13, Math.PI / 8),
  [[8, 3], [22, 3], [26, 8], [26, 22], [22, 27], [8, 27], [4, 22], [4, 8]],
  [[15, 1], [25, 10], [23, 19], [15, 29], [7, 19], [5, 10]],
  ring(6, 13.5),
  [[15, 1], [20, 9], [25, 17], [23, 24], [15, 28.5], [7, 24], [5, 17], [10, 9]],
];

/** Facets run from the outline to the flat top, each lit from the upper left. */
function stone(cut, lit) {
  const top = cut.map(([x, y]) => [15 + (x - 15) * 0.52, 15 + (y - 15) * 0.52]);
  const points = (list) => list.map((p) => p.map((n) => +n.toFixed(1)).join(',')).join(' ');
  const facets = cut.map((a, i) => {
    const j = (i + 1) % cut.length;
    const mx = (a[0] + cut[j][0]) / 2 - 15;
    const my = (a[1] + cut[j][1]) / 2 - 15;
    const light = (-0.55 * mx - 0.83 * my) / Math.hypot(mx, my);
    return s('polygon', { points: points([a, cut[j], top[j], top[i]]),
      class: light > 0 ? 'gem-light' : 'gem-dark', 'fill-opacity': +(Math.abs(light) * 0.42 + 0.04).toFixed(2) });
  });
  return s('svg', { viewBox: '0 0 30 30', class: `gem ${lit ? 'is-lit' : 'is-spent'}`, 'aria-hidden': 'true' },
    s('polygon', { points: points(cut), class: 'gem-body' }), facets,
    s('polygon', { points: points(top), class: 'gem-top' }),
    lit ? s('path', { d: 'M11 12.5l3.5-2.5', class: 'gem-glint' }) : null);
}

/**
 * Things to spend, as stones. `onSpend(item, index)` makes each row a button
 * that spends one; if it fails the stone lights up again. More than sixteen
 * of something is one stone and a bar.
 */
export function gems({ items = [], title = 'What you can spend', onSpend = null, ...o } = {}) {
  const key = String(o.id || title);
  const word = el('p', { class: 'chart-word', role: 'status', hidden: true });
  const list = items.map((it) => ({ ...it, max: Math.max(0, Math.floor(num(it.max))),
    left: Math.max(0, Math.floor(num(it.left))) }));
  let fig;
  const rows = list.map((it, i) => {
    const node = el(onSpend ? 'button' : 'div', { class: 'gem-row', ...(onSpend ? { type: 'button' } : { role: 'group' }) });
    node.style.setProperty('--c', tone(it.colour, i));
    let busy = false;
    const draw = () => {
      const many = Math.max(it.max, it.left);
      const cut = CUTS[(it.cut ?? i) % CUTS.length];
      const pile = many > 16
        ? [stone(cut, it.left > 0), el('span', { class: 'gem-bar' }, (() => {
          const bar = el('span', {});
          bar.style.width = `${clamp(it.left / it.max, 0, 1) * 100}%`;
          return bar;
        })())]
        : Array.from({ length: many }, (_, n) => stone(cut, n < it.left));
      node.replaceChildren(el('span', { class: 'gem-name' }, it.label,
        it.note ? el('small', {}, it.note) : ''),
      el('span', { class: 'gem-pile' }, pile),
      el('span', { class: 'gem-count' }, el('strong', {}, String(it.left)), ` / ${it.max}`));
      const said = `${it.label}: ${it.left} of ${it.max} left`;
      node.setAttribute('aria-label', onSpend ? `${it.left ? 'Spend one' : 'Spent'}, ${said}` : said);
      // Not `disabled`: that would drop the focus of whoever spent the last.
      if (onSpend) node.setAttribute('aria-disabled', String(!it.left || busy));
    };
    draw();
    if (onSpend) {
      keepFocus(node, `chart:${key}:${it.id ?? it.label}`);
      node.addEventListener('click', async () => {
        if (busy || !it.left) return;
        busy = true;
        it.left -= 1;
        word.hidden = true;
        draw();
        try {
          if (await onSpend(items[i], i) === false) throw new Error('refused');
        } catch {
          it.left += 1;
          word.textContent = `${it.label} was not spent. Try once more.`;
          word.hidden = false;
        }
        busy = false;
        draw();
        fig.refresh();
      });
    }
    return node;
  });
  fig = frame({ title, ...o }, {
    form: 'gems', none: !list.length, sorry: 'Nothing to spend yet. New powers bring new stones.',
    body: el('div', { class: 'gem-rows' }, rows, word), live: Boolean(onSpend),
    summary: list.map((it) => `${it.label} ${it.left} of ${it.max}`).join(', '),
    table: () => ({ head: ['Name', 'Left', 'Most'], rows: list.map((it) => [it.label, fmt(it.left), fmt(it.max)]) }),
  });
  return fig;
}

/* ------------------------------------------------------------------ */
/* clocks                                                              */
/* ------------------------------------------------------------------ */

const spoke = (r, turn) => [60 + r * Math.sin(turn * 2 * Math.PI), 60 - r * Math.cos(turn * 2 * Math.PI)];

function face(filled, size, colour) {
  const wedge = (i) => {
    const out = 1.6 / (2 * Math.PI * 47);
    const inn = 1.6 / (2 * Math.PI * 21);
    const [a, b] = [i / size, (i + 1) / size];
    const p = [spoke(47, a + out), spoke(47, b - out), spoke(21, b - inn), spoke(21, a + inn)]
      .map((q) => q.map((n) => n.toFixed(2)).join(' '));
    const big = 1 / size > 0.5 ? 1 : 0;
    return s('path', { d: `M${p[0]}A47 47 0 ${big} 1 ${p[1]}L${p[2]}A21 21 0 ${big} 0 ${p[3]}Z`,
      fill: colour, class: i < filled ? 'clock-on' : 'clock-off' });
  };
  const hand = s('path', { d: 'M60 27L63.2 60A3.2 3.2 0 0 1 56.8 60Z', class: 'clock-hand' });
  hand.setAttribute('transform', `rotate(${(clamp(filled / size, 0, 1) * 360).toFixed(1)} 60 60)`);
  return s('svg', { viewBox: '0 0 120 120', class: 'clock-face', 'aria-hidden': 'true' },
    s('circle', { cx: 60, cy: 60, r: 55, class: 'clock-rim' }),
    s('circle', { cx: 60, cy: 60, r: 51, class: 'clock-rim thin' }),
    Array.from({ length: size }, (_, i) => wedge(i)),
    s('path', { d: 'M60 2l4.5 6-4.5 5-4.5-5z', class: 'clock-crown' }),
    hand, s('circle', { cx: 60, cy: 60, r: 5.5, class: 'clock-hub' }));
}

/** Several clocks in a row: items are { id, label, filled, size, note, colour }. */
export function dials({ items = [], title = 'Clocks', edit = null, ...o } = {}) {
  const key = String(o.id || title);
  const list = items.map((it) => ({ ...it, size: clamp(Math.floor(num(it.size, 6)), 1, 24),
    filled: num(it.filled) }));
  let fig;
  const now = [];
  const cells = list.map((it, i) => {
    const at = el('div', { class: 'clock-dial' });
    const said = el('strong', {});
    const full = el('span', { class: 'clock-struck' }, 'Struck');
    const count = el('div', { class: 'clock-count' }, said, ` / ${it.size}`, full);
    const draw = () => {
      const v = now[i]();
      full.hidden = v < it.size;
      at.replaceChildren(face(v, it.size, tone(full.hidden ? it.colour : 'bad')));
      said.textContent = fmt(v);
    };
    const cell = el('div', { class: 'clock' }, at, el('div', { class: 'clock-name' }, it.label), count,
      it.note ? el('div', { class: 'clock-note' }, it.note) : '');
    if (edit) {
      let pressed = null;
      const ed = editor(`${key}/${it.id ?? it.label}`, {
        row: it, value: it.filled, target: at,
        edit: { ...edit, min: 0, max: it.size, step: num(edit.step, 1) || 1 },
        text: (v) => `${v} of ${it.size}${v >= it.size ? ', struck' : ''}`,
        changed: () => { draw(); fig?.refresh(); },
        toValue: (ev, dragging) => {
          const box = at.getBoundingClientRect();
          const turn = Math.atan2(ev.clientX - box.left - box.width / 2, box.top + box.height / 2 - ev.clientY);
          const part = Math.ceil((((turn / (2 * Math.PI)) + 1) % 1) * it.size) || 1;
          const v = now[i]();
          if (!dragging) {
            // As on the Deck: pressing the last filled part empties it.
            pressed = { part, gives: part === v ? part - 1 : part };
            return pressed.gives;
          }
          if (pressed?.part === part) return pressed.gives;
          pressed = null;
          // Past twelve o'clock it stops, rather than leaping to the far end.
          if (v >= it.size * 0.75 && part <= it.size * 0.25) return it.size;
          if (v <= it.size * 0.25 && part > it.size * 0.75) return 0;
          return part;
        },
      });
      now[i] = ed.value;
      at.classList.add('is-live');
      // The number to type stands where the number to read would.
      said.replaceWith(ed.input);
      cell.append(ed.word);
    } else now[i] = () => it.filled;
    draw();
    return cell;
  });
  fig = frame({ title, ...o }, {
    form: o.form === 'dial' ? 'dial' : 'dials', none: !list.length,
    sorry: 'No clocks are running. Enjoy the quiet.',
    body: el('div', { class: 'clock-row-set' }, cells), live: Boolean(edit),
    summary: list.map((it) => `${it.label} ${it.filled} of ${it.size}`).join(', '),
    table: () => ({ head: ['Clock', 'Filled', 'Parts'], rows: list.map((it, i) => [it.label, fmt(now[i]()), fmt(it.size)]) }),
  });
  return fig;
}

/** One clock. */
export function dial({ label, filled, size, title = '', edit = null, note, colour, id, ...o } = {}) {
  return dials({ ...o, form: 'dial', id: id || title || label, title, edit,
    items: size > 0 ? [{ id, label, filled, size, note, colour }] : [] });
}

/* ------------------------------------------------------------------ */
/* the gauge                                                           */
/* ------------------------------------------------------------------ */

/**
 * How hard a fight is. `bands` go up: { to, label, status }, where status is
 * good, warn, bad or nothing. The last `to` may be left out: no upper end.
 */
export function gauge({ value, bands = [], title, unit = '', ...o } = {}) {
  const v = Math.max(0, num(value));
  const list = [];
  bands.forEach((b, i) => {
    const from = i ? list[i - 1].to : 0;
    const open = !Number.isFinite(b.to);
    list.push({ ...b, from, open, to: open ? Math.max(from * 1.35, from + 1) : Math.max(num(b.to), from) });
  });
  const max = list.at(-1)?.to || 1;
  const here = list.find((b) => v < b.to) || list.at(-1);
  const colour = (b) => (b.status ? tone(b.status) : 'var(--muted)');
  const paint = (w) => {
    const r = Math.min(w / 2 - 34, 128);
    const cx = w / 2;
    const cy = r + 26;
    const spot = (rad, of) => [cx - rad * Math.cos(of * Math.PI), cy - rad * Math.sin(of * Math.PI)];
    const marks = [];
    const spots = [];
    let free = -1;
    list.forEach((b, i) => {
      const [a, z] = [b.from / max, b.to / max];
      const gap = 1 / (Math.PI * r);
      const on = b === here;
      const thick = on ? 22 : 14;
      const p = [spot(r, a + (i ? gap : 0)), spot(r, z - (b === list.at(-1) ? 0 : gap)),
        spot(r - thick, z - (b === list.at(-1) ? 0 : gap)), spot(r - thick, a + (i ? gap : 0))].map((q) => q.join(' '));
      marks.push(s('path', { d: `M${p[0]}A${r} ${r} 0 0 1 ${p[1]}L${p[2]}A${r - thick} ${r - thick} 0 0 0 ${p[3]}Z`,
        fill: colour(b), class: on ? 'gauge-on' : 'gauge-off' }));
      if (i && (a - free) * Math.PI * r > 34) {
        free = a;
        const [tx, ty] = spot(r + 12, a);
        marks.push(txt(tx, ty + 4, fmt(b.from), { cls: 'm n', size: 13,
          anchor: a < 0.45 ? 'end' : a > 0.55 ? 'start' : 'middle' }));
      }
      const m = spot(r - 8, (a + z) / 2);
      spots.push({ x: m[0] - 14, y: m[1] - 14, w: 28, h: 28, tip: { title: b.label, rows: [{
        value: b.open ? `${fmt(b.from)} and up` : `${fmt(b.from)} to ${fmt(b.to)}`, label: unit, colour: colour(b) }] } });
    });
    const turn = clamp(v / max, 0, 1) * 180;
    marks.push(s('path', { d: `M${cx - r + 28} ${cy}L${cx} ${cy - 5}A5 5 0 0 1 ${cx} ${cy + 5}Z`, class: 'gauge-needle',
      transform: `rotate(${turn.toFixed(2)} ${cx} ${cy})` }),
    s('circle', { cx, cy, r: 8, class: 'clock-hub' }),
    txt(cx, cy + 36, here.label, { cls: 'b', size: 20, anchor: 'middle' }),
    txt(cx, cy + 56, fmt(v, unit), { cls: 'm n', size: 14, anchor: 'middle' }));
    return { height: cy + 64, marks, spots };
  };
  return frame({ title, ...o }, {
    form: 'gauge', none: !list.length || !Number.isFinite(Number(value ?? NaN)),
    sorry: 'No fight to weigh yet. Add some foes.',
    paint, summary: here ? `${here.label}, ${fmt(v, unit)}` : '',
    legend: list.map((b) => ({ label: b.label, colour: colour(b) })),
    table: () => ({ head: ['Band', 'From', 'To', 'This fight'], rows: list.map((b) => [
      b.label, fmt(b.from), b.open ? 'and up' : fmt(b.to), b === here ? fmt(v) : '']) }),
  });
}

/* ------------------------------------------------------------------ */
/* the six abilities                                                   */
/* ------------------------------------------------------------------ */

/** `scores` are { label, value, mod }, in the order they are read out. */
export function abilityShape({ scores = [], title = 'Abilities', ...o } = {}) {
  const list = scores.map((a) => ({ ...a, value: num(a.value) }));
  const mod = (a) => fmt(num(a.mod, Math.floor((a.value - 10) / 2)), '', true).replace(/^0$/, '+0');
  const most = Math.max(20, ...list.map((a) => a.value));
  const paint = (w) => {
    const r = clamp(w / 2 - 74, 60, 112);
    const cx = w / 2;
    const cy = r + 58;
    const at = (i, of) => {
      const a = (i * 2 * Math.PI) / list.length;
      return [cx + r * of * Math.sin(a), cy - r * of * Math.cos(a)];
    };
    const shape = (of) => list.map((_, i) => at(i, typeof of === 'function' ? of(i) : of).map((n) => n.toFixed(1)).join(',')).join(' ');
    const reach = (i) => clamp(list[i].value / most, 0, 1);
    const marks = [s('polygon', { points: shape(1), class: 'web-rim' }),
      s('polygon', { points: shape(0.5 * (20 / most)), class: 'chart-ref' }),
      list.map((_, i) => s('line', { x1: cx, y1: cy, x2: at(i, 1)[0], y2: at(i, 1)[1], class: 'chart-grid' })),
      s('polygon', { points: shape(reach), class: 'web-shape' })].flat();
    const spots = [];
    list.forEach((a, i) => {
      const [x, y] = at(i, reach(i));
      marks.push(s('circle', { cx: x, cy: y, r: 5, class: 'web-dot chart-dot' }));
      const [ex, ey] = at(i, 1);
      const side = Math.sign(Math.round(ex - cx));
      const lx = ex + side * 41;
      const ly = side ? ey + 2 : ey < cy ? ey - 28 : ey + 34;
      marks.push(txt(lx, ly - 9, a.label, { cls: 'm', size: 13, anchor: 'middle' }),
        s('text', { x: lx, y: ly + 11, class: 'ct b n', 'text-anchor': 'middle', 'font-size': 20 },
          String(a.value), s('tspan', { class: 'm', 'font-size': 14, dx: 4 }, mod(a))));
      spots.push({ x: lx - 32, y: ly - 24, w: 64, h: 42, tip: { title: a.name || a.label,
        rows: [{ value: String(a.value), label: `modifier ${mod(a)}` }] } });
    });
    const foot = Math.max(...spots.map((p) => p.y + p.h)) + 24;
    marks.push(txt(cx, foot - 4, '- - 10, an ordinary person', { cls: 'm', size: 13, anchor: 'middle' }));
    return { height: foot + 2, marks, spots };
  };
  return frame({ title, ...o }, {
    form: 'abilityShape', none: list.length < 3, sorry: 'No scores yet. Choose them in Build.',
    paint, summary: list.map((a) => `${a.name || a.label} ${a.value}, modifier ${mod(a)}`).join('. '),
    table: () => ({ head: ['Ability', 'Score', 'Modifier'], rows: list.map((a) => [a.name || a.label, fmt(a.value), mod(a)]) }),
  });
}
