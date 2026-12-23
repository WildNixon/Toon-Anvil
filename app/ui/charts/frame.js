/**
 * What every chart stands in: figure, title, picture, tooltip, legend and
 * the table of the same numbers.
 *
 * A chart hands over `paint(width)`, which returns what to draw and where the
 * readable spots are. The frame does the rest once, for all of them: it draws
 * again when the space changes, reads a spot out by pointer, touch or arrow
 * key, and keeps the table one tap away.
 *
 * Every word a person typed goes in as a text node. Colours are CSS variables,
 * or a colour stored on a record (a faction's own), which is checked first.
 */

import { el } from '../../core/store.js';

const NS = 'http://www.w3.org/2000/svg';

/** `s('rect', {x: 1})`: el() for SVG. */
export function s(tag, attrs = {}, ...children) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'fill' || k === 'stroke') node.style[k] = v;
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

/* ---------- numbers, words, colours ---------- */

export const num = (v, or = 0) => (Number.isFinite(Number(v)) ? Number(v) : or);
export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** 1234.5 with "gp" is "1,234.5 gp"; "x" goes in front, as on a price dial. */
export function fmt(v, unit = '', signed = false) {
  const n = num(v);
  const digits = Math.abs(n).toLocaleString(undefined, { maximumFractionDigits: 2 });
  const text = `${n < 0 ? '-' : signed && n > 0 ? '+' : ''}${digits}`;
  if (unit === 'x') return `x${text}`;
  return unit ? `${text} ${unit}` : text;
}

const NAMED = { good: '--chart-good', warn: '--chart-warn', bad: '--chart-bad' };
const PLAIN = /^(#[0-9a-f]{3,8}|(rgb|hsl|oklch)a?\([\d\s.,%/]+\))$/i;

/** The seventh and later series are grey: a made-up hue would match another. */
export const slot = (i) => (i < 6 ? `var(--chart-${i + 1})` : 'var(--muted)');

/**
 * A colour a caller gave: a token name, a status word, or a stored colour,
 * which is pulled toward the ink so that it shows on parchment and by candle.
 */
export function tone(colour, i = 0) {
  if (!colour) return slot(i);
  const c = String(colour).trim();
  if (NAMED[c]) return `var(${NAMED[c]})`;
  if (/^--[\w-]+$/.test(c)) return `var(${c})`;
  if (/^var\(--[\w-]+\)$/.test(c)) return c;
  return PLAIN.test(c) ? `color-mix(in oklab, ${c} 68%, var(--ink))` : slot(i);
}

let pen = null;
/** How wide a piece of text will be, in the face the page uses. */
export function textWidth(text, size = 14, weight = 400) {
  pen = pen || document.createElement('canvas').getContext('2d');
  const face = getComputedStyle(document.documentElement).getPropertyValue('--ui').trim();
  pen.font = `${weight} ${size}px ${face || 'sans-serif'}`;
  return pen.measureText(String(text)).width * 1.04 + 1;
}

/** The text, or as much of it as fits. The whole of it is in the table. */
export function fit(text, room, size = 14, weight = 400) {
  const full = String(text ?? '');
  if (textWidth(full, size, weight) <= room) return full;
  let n = full.length;
  while (n > 1 && textWidth(`${full.slice(0, n)}…`, size, weight) > room) n -= 1;
  return `${full.slice(0, n).trimEnd()}…`;
}

export function txt(x, y, text, { cls = '', anchor = 'start', size = 14 } = {}) {
  return s('text', { x, y, class: `ct ${cls}`, 'text-anchor': anchor, 'font-size': size }, text);
}

/** Round numbers for an axis that covers lo to hi. */
export function ticks(lo, hi, want = 4, whole = false) {
  const span = hi - lo || 1;
  const raw = span / want;
  const mag = 10 ** Math.floor(Math.log10(raw));
  let step = [1, 2, 5, 10].map((m) => m * mag).find((m) => m >= raw * 0.999) || raw;
  if (whole) step = Math.max(1, Math.round(step));
  const out = [];
  for (let v = Math.floor(lo / step) * step; v < hi + step * 0.999; v += step) {
    out.push(+v.toFixed(6));
  }
  return out;
}

/** An upright bar: round where the value is, square on its baseline. */
export function column(x, y, w, h, r = 4) {
  const q = Math.min(r, w / 2, h);
  return `M${x} ${y + h}V${y + q}Q${x} ${y} ${x + q} ${y}H${x + w - q}Q${x + w} ${y} ${x + w} ${y + q}V${y + h}Z`;
}

/** A bar lying down, growing right, or left with a negative width. */
export function lying(x, y, w, h, r = 4) {
  const q = Math.min(r, Math.abs(w), h / 2) * Math.sign(w || 1);
  const e = x + w;
  const a = Math.abs(q);
  return `M${x} ${y}H${e - q}Q${e} ${y} ${e} ${y + a}V${y + h - a}Q${e} ${y + h} ${e - q} ${y + h}H${x}Z`;
}

/* ---------- things that outlive a redraw ---------- */

const opened = new Set();
let held = null;   // the control that has the focus: { key, node }

if (typeof document !== 'undefined') {
  // The person went somewhere else, so nothing is owed back to them.
  for (const type of ['focusin', 'pointerdown']) {
    document.addEventListener(type, (ev) => {
      if (held && ev.target !== held.node) held = null;
    }, true);
  }
}

/**
 * Screens redraw by rebuilding, and not all of them put the focus back. A
 * control that had it and was thrown away hands it to its replacement, unless
 * the person has gone on to something else.
 */
export function keepFocus(node, key) {
  node.dataset.keep = key;
  node.addEventListener('focus', () => { held = { key, node }; });
  node.addEventListener('blur', () => queueMicrotask(() => {
    if (held?.node === node && node.isConnected && document.activeElement !== node) held = null;
  }));
  if (held?.key === key) {
    requestAnimationFrame(() => {
      if (held?.key !== key || held.node.isConnected || !node.isConnected) return;
      if (document.activeElement && document.activeElement !== document.body) return;
      node.focus({ preventScroll: true });
    });
  }
  return node;
}

/* ---------- the parts below the picture ---------- */

function legendOf(items) {
  return el('ul', { class: 'chart-legend' }, items.map((it) => {
    const key = el('span', { class: `chart-key ${it.kind || ''}`, 'aria-hidden': 'true' });
    key.style.setProperty('--c', it.colour);
    return el('li', {}, key, it.label);
  }));
}

function tableOf({ head, rows }, key, caption) {
  const box = el('details', { class: 'chart-numbers', 'data-keep': `chart:${key}:numbers` });
  box.open = opened.has(key);
  box.dataset.opened = String(box.open);
  box.addEventListener('toggle', () => {
    if (box.isConnected) opened[box.open ? 'add' : 'delete'](key);
  });
  box.append(el('summary', {}, 'Show the numbers'));
  const table = el('table', {}, el('caption', { class: 'vh' }, caption));
  table.append(el('thead', {}, el('tr', {}, head.map((h) => el('th', { scope: 'col' }, h)))));
  table.append(el('tbody', {}, rows.map((r) => el('tr', {}, r.map((cell, i) => (
    i ? el('td', {}, cell) : el('th', { scope: 'row' }, cell)))))));
  box.append(el('div', { class: 'chart-scroll' }, table));
  return box;
}

/* ---------- the tooltip and the readable spots ---------- */

function reader(plot, tip, said, state) {
  let at = -1;
  const lit = s('g', { class: 'chart-lit' });
  const hide = () => { at = -1; tip.hidden = true; lit.replaceChildren(); };
  const show = (i, aloud = false) => {
    const spot = state.spots[i];
    if (!spot) { hide(); return; }
    at = i;
    const { title, rows = [], note } = spot.tip;
    tip.replaceChildren(el('div', { class: 'chart-tip-title' }, title),
      ...rows.map((r) => {
        const row = el('div', { class: 'chart-tip-row' });
        if (r.colour) {
          const key = el('span', { class: 'chart-key line' });
          key.style.setProperty('--c', r.colour);
          row.append(key);
        }
        row.append(el('strong', {}, r.value), r.label ? el('span', {}, r.label) : '');
        return row;
      }), note ? el('div', { class: 'chart-tip-note' }, note) : '');
    tip.hidden = false;
    const cx = spot.x + spot.w / 2;
    tip.style.left = `${clamp(cx - tip.offsetWidth / 2, 0, Math.max(0, plot.clientWidth - tip.offsetWidth))}px`;
    const above = spot.y - tip.offsetHeight - 8;
    // Over the mark, or under it when there is no room over it.
    tip.style.top = `${above < -40 ? spot.y + spot.h + 8 : above}px`;
    lit.replaceChildren(state.along === 'x'
      ? s('line', { x1: cx, x2: cx, y1: spot.y, y2: spot.y + spot.h, class: 'chart-cross' })
      : s('rect', { x: spot.x, y: spot.y, width: spot.w, height: spot.h, rx: 4, class: 'chart-wash' }));
    if (aloud) {
      said.textContent = [title, ...rows.map((r) => `${r.label || ''} ${r.value}`), note]
        .filter(Boolean).join(', ');
    }
  };
  const nearest = (ev) => {
    const box = plot.getBoundingClientRect();
    const x = ev.clientX - box.left;
    const y = ev.clientY - box.top;
    let best = -1;
    let far = Infinity;
    state.spots.forEach((p, i) => {
      const dx = Math.max(p.x - x, 0, x - p.x - p.w);
      const dy = state.along === 'x' ? 0 : Math.max(p.y - y, 0, y - p.y - p.h);
      if (dx + dy < far) { far = dx + dy; best = i; }
    });
    return far < 40 ? best : -1;
  };
  const point = (ev) => {
    const i = nearest(ev);
    if (i < 0) hide(); else if (i !== at) show(i);
  };
  plot.addEventListener('pointermove', (ev) => { if (ev.pointerType !== 'touch') point(ev); });
  plot.addEventListener('pointerleave', (ev) => { if (ev.pointerType !== 'touch') hide(); });
  // A finger taps a mark to read it and taps it again to put it away.
  plot.addEventListener('click', (ev) => {
    if (ev.pointerType !== 'touch' || ev.target.closest('input')) return;
    const i = nearest(ev);
    if (i === at) hide(); else show(i);
  });
  plot.addEventListener('focusin', (ev) => {
    if (ev.target === plot && plot.matches(':focus-visible')) show(Math.max(0, at), true);
  });
  plot.addEventListener('focusout', hide);
  plot.addEventListener('keydown', (ev) => {
    if (ev.target !== plot) return;
    const last = state.spots.length - 1;
    const to = { ArrowRight: at + 1, ArrowDown: at + 1, ArrowLeft: at - 1, ArrowUp: at - 1,
      Home: 0, End: last }[ev.key];
    if (ev.key === 'Escape') { hide(); return; }
    if (to === undefined || last < 0) return;
    ev.preventDefault();
    show(clamp(to, 0, last), true);
  });
  return { lit, refresh: () => { if (at >= 0) show(at); }, hide };
}

/* ---------- the frame ---------- */

/**
 * @param {object} o  what the caller passed: title, note, answer, id, empty
 * @param {object} c  form, summary, table {head, rows}, legend, none (nothing
 *   to draw), sorry (the sentence then), along ('x' for a crosshair) and one
 *   of  paint(width) -> { height, marks, spots }  or  body (HTML).
 *   `over` is a layer of controls laid on the picture; `place(width)` moves
 *   them after each paint.
 */
export function frame(o, c) {
  const title = String(o.title || '');
  const key = String(o.id || title || c.form);
  const fig = el('figure', { class: 'chart', 'data-chart': c.form });
  if (title) fig.append(el('figcaption', { class: 'chart-title' }, title));
  if (c.none) {
    fig.classList.add('is-empty');
    fig.append(el('p', { class: 'chart-empty' }, o.empty || c.sorry));
    return fig;
  }
  if (o.answer) fig.append(el('p', { class: 'chart-answer' }, o.answer));

  const summary = () => [title, o.answer, typeof c.summary === 'function' ? c.summary() : c.summary]
    .filter(Boolean).map((t) => String(t).replace(/[.\s]+$/, '')).join('. ');

  let repaint = () => {};
  if (c.paint) {
    const state = { spots: [], along: c.along || 'mark' };
    const plot = el('div', {
      class: 'chart-plot', role: 'group', tabindex: '0',
      'aria-label': `${title || o.label || 'Chart'}: arrow keys read the values`,
    });
    const svg = s('svg', { role: 'img', 'aria-label': summary() });
    const tip = el('div', { class: 'chart-tip', hidden: true, 'aria-hidden': 'true' });
    const said = el('div', { class: 'vh', 'aria-live': 'polite' });
    const read = reader(plot, tip, said, state);
    let width = 0;
    repaint = (w = width) => {
      width = w;
      const out = c.paint(w);
      svg.setAttribute('viewBox', `0 0 ${w} ${out.height}`);
      svg.setAttribute('width', w);
      svg.setAttribute('height', out.height);
      svg.setAttribute('aria-label', summary());
      svg.replaceChildren(read.lit, ...out.marks);
      state.spots = out.spots || [];
      c.place?.(w);
      read.refresh();
    };
    plot.append(svg, ...(c.over ? [c.over] : []), tip, said);
    keepFocus(plot, `chart:${key}:plot`);
    fig.append(plot);
    repaint(320);
    const eye = new ResizeObserver(() => {
      if (!plot.isConnected) { eye.disconnect(); return; }
      const w = Math.floor(plot.clientWidth);
      // Next frame: a repaint changes the height, and a size changed inside
      // its own notice is an error the browser reports on the window.
      if (w > 0 && w !== width) requestAnimationFrame(() => { if (plot.isConnected && w !== width) repaint(w); });
    });
    eye.observe(plot);
  } else {
    fig.append(c.body);
    if (!c.live) c.body.prepend(el('p', { class: 'vh' }, summary()));
  }

  if (c.legend?.length > 1) fig.append(legendOf(c.legend));
  if (o.note) fig.append(el('p', { class: 'chart-note' }, o.note));
  let table = tableOf(c.table(), key, title || 'The numbers');
  fig.append(table);
  /** After an edit: the picture and the table say the same thing. */
  fig.refresh = () => {
    repaint();
    const next = tableOf(c.table(), key, title || 'The numbers');
    table.querySelector('tbody').replaceWith(next.querySelector('tbody'));
  };
  fig.chartKey = key;
  return fig;
}
