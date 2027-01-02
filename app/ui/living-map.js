/**
 * A living map, drawn: a scene or the world, as core/living-map.js has it. It is one
 * and the same on the DM's desk, on a phone and on the big screen, and it draws
 * what it is handed. What a player may not see is not in there, so it hides nothing.
 *
 *   under    an SVG: the ground, the rooms or the lands, what stands there, who is there
 *   dark     a canvas: night and lamplight, in few dots because light has no edges
 *   sky      a canvas: rain, snow, fog and what bursts
 *   over     an SVG: names, and the ring of what was picked. Night does not fall on them.
 *
 * Names come out of books and from the DM's keyboard: they go in as text, never as
 * markup. Only the drawings of map-drawings.js, which are our own, are markup.
 *
 * It moves while it is in sight and not otherwise, and hardly at all for somebody
 * whose system asks for less motion.
 */

import { el } from '../core/store.js';
import { FOOT, blob, dice, inside, wallOf } from '../core/map-shape.js';
import { DRAWINGS, RELIEF } from './map-drawings.js';

const SQ = 40;             // the points of a square: core/grid.js
const NS = 'http://www.w3.org/2000/svg';
const s = (tag, attrs = {}, ...inner) => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) n.setAttribute(k, v);
  n.append(...inner.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return n;
};
const drawing = (name, attrs = {}) => { const g = s('g', attrs); g.innerHTML = Object.hasOwn(DRAWINGS, name) ? DRAWINGS[name] : DRAWINGS.rock; return g; };
const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const calm = () => Boolean(globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches);

/** A smooth shut line through points, as the coasts of the Shattered Isles are drawn. */
function shut(p) {
  const n = p.length;
  const f = (v) => Math.round(v * 10) / 10;
  let d = `M${f(p[0][0])},${f(p[0][1])}`;
  for (let i = 0; i < n; i += 1) {
    const [a, b, c, e] = [p[(i - 1 + n) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]];
    d += `C${f(b[0] + (c[0] - a[0]) / 6)},${f(b[1] + (c[1] - a[1]) / 6)} ${f(c[0] - (e[0] - b[0]) / 6)},${f(c[1] - (e[1] - b[1]) / 6)} ${f(c[0])},${f(c[1])}`;
  }
  return `${d}Z`;
}
const larger = (p, x, y, k) => p.map(([a, b]) => [x + (a - x) * k, y + (b - y) * k]);

// ground: [what lies around, the floor, a second tone of it, the edge, the way]
const LOOKS = {
  forest: ['#4c6b3f', '#8fa864', '#a3b873', '#3c5631', '#cdb685'], grass: ['#7f9e58', '#a9bf74', '#bccd86', '#647f43', '#d5c08f'], swamp: ['#46573f', '#76855a', '#889767', '#35442f', '#9b8f66'],
  desert: ['#d3ae6a', '#e6cb8f', '#efd9a6', '#a9834a', '#f3e2b8'], snow: ['#cfdde6', '#eef4f7', '#ffffff', '#9db4c3', '#dbe5eb'], mountain: ['#7d766d', '#aaa295', '#bab2a4', '#575049', '#c9bfa9'],
  coast: ['#3f86a8', '#e6d3a0', '#f0e1b8', '#b79a5e', '#f3e7c4'], town: ['#8b8377', '#c0b6a3', '#cec5b3', '#5f584e', '#d8cfbd'], grave: ['#4a5547', '#75806a', '#828d76', '#353e33', '#9a947f'],
  hall: ['#241a14', '#a67c4e', '#b38a5b', '#4b3320', '#8a6540'], stone: ['#17181c', '#8d8a86', '#999691', '#3f3d3b', '#6c6966'], temple: ['#1c1b22', '#c9c2b2', '#d6d0c2', '#6c6455', '#a39c8c'],
  crypt: ['#111318', '#737780', '#7f838c', '#30333a', '#575a62'], cave: ['#131018', '#6f6672', '#7c7380', '#372f3d', '#544c59'], lava: ['#1b0d0a', '#5e4640', '#6c524b', '#2c1a16', '#a34a24'],
  ship: ['#2c6a8c', '#b08a58', '#bd9866', '#553b1f', '#8a6540'], void: ['#1b1638', '#5d5193', '#6d61a5', '#2c2456', '#8577c4'],
};
const LANDS = { forest: ['#6d9a52', '#4f7f41'], mountain: ['#a79d8e', '#857a6c'], swamp: ['#7f9266', '#5f7a5c'], coast: ['#cfd08c', '#93b46a'], underdark: ['#857c93', '#5f566f'], urban: ['#c3b78f', '#a5a36f'],
  desert: ['#e8cc8c', '#d5a866'], arctic: ['#f0f5f7', '#cfdfe8'], grave: ['#97a088', '#737d6b'], planar: ['#a696d8', '#7a68bd'], plains: ['#b9d08a', '#96b566'] };

/* light: [the colour of the dark, how dark, whether lamps show in it] */
const DARK = { day: [[20, 30, 60], 0], dusk: [[74, 32, 62], 0.3], night: [[10, 16, 52], 0.62], lamps: [[40, 20, 8], 0.34], dark: [[6, 6, 14], 0.78], fire: [[60, 14, 4], 0.4] };

const LAYERS = [['names', 'Names'], ['light', 'Light'], ['sky', 'Weather']];

/**
 * Make one: { node, draw(picture), pick(id), see(x, y, w), all(), stop() }.
 * `dim`: how much of the night is drawn; the DM has to see in it. `follow`: it goes where the picture says to look. `onPick(id)`: a press on a thing, or
 * null for the ground. `onPaint([x, y], first)`: the hand goes over the map while `painting()` is true, and neither drags nor looks; null when it is lifted. `only(thing)`: what a hand can take at all. `onEnter(spot)`: Enter was pressed, with the middle of what is in view. `onMove(id, x, y)`: a thing was dragged. `keys`: the buttons are there.
 */
export function livingMap({ dim = 1, follow = false, onPick = null, onMove = null, onEnter = null, onPaint = null, painting = () => false, only = null, keys = true, label = 'The map', mine = () => false } = {}) {
  const under = s('svg', { class: 'lm-under', 'aria-hidden': 'true', preserveAspectRatio: 'xMidYMid meet' });
  const over = s('svg', { class: 'lm-over', 'aria-hidden': 'true', preserveAspectRatio: 'xMidYMid meet' });
  const dark = el('canvas', { class: 'lm-dark', 'aria-hidden': 'true' });
  const sky = el('canvas', { class: 'lm-sky', 'aria-hidden': 'true' });
  const said = el('div', { class: 'lm-say', role: 'status', 'aria-live': 'polite', hidden: true });
  const title = el('div', { class: 'lm-title', hidden: true });
  const stage = el('div', { class: 'lm-stage', role: 'img', tabindex: '0', 'aria-label': label }, under, dark, sky, over);
  const off = new Set();
  const key = (name, words, press, more = {}) => el('button', { type: 'button', class: 'lm-key', 'aria-label': name, title: name, onClick: press, ...more }, words);
  const layerKey = ([id, name]) => key(name, name, (e) => { if (off.has(id)) off.delete(id); else off.add(id); e.currentTarget.setAttribute('aria-pressed', String(!off.has(id))); node.classList.toggle(`no-${id}`, off.has(id)); paintDark(0); }, { 'aria-pressed': 'true', 'data-layer': id });
  const bar = keys ? el('div', { class: 'lm-keys', role: 'group', 'aria-label': 'The map' }, key('Closer', '+', () => zoom(1.5)), key('Further away', '\u2212', () => zoom(1 / 1.5)), key('All of it', 'All', () => all()), LAYERS.map(layerKey)) : null;
  const node = el('div', { class: `lm${onMove ? ' is-desk' : ''}${keys ? ' has-keys' : ''}` }, ...[stage, title, said, bar].filter(Boolean));

  let pic = null;
  let was = '';                    // what the ground was drawn from: it is not drawn again for somebody who walks
  let ground = null;
  let crowd = null;
  let names = null;
  const bodies = new Map();        // id -> { g, name, t, x, y, from, to, began }
  let picked = null;
  let view = null;                 // { x, y, w }: the middle, and how wide
  let goal = null;
  let fits = { w: 1600, h: 1000, x: 800, y: 500 };
  let lastFx = 0;
  let parts = [];
  let drops = [];
  let size = { w: 0, h: 0 };
  let frame = 0;
  let last = 0;
  let lastDark = 0;
  let handled = false;             // a player who moved the map themselves is not pulled about by less than a new look
  let lastLook = '';

  /* ---- where one looks ---- */

  const ratio = () => (size.h && size.w ? size.h / size.w : 0.625);
  const wide = () => Math.max(fits.w, fits.h / ratio());
  const clampView = (v) => {
    const w = held(v.w, 160, wide());
    const h = w * ratio();
    return { w, x: w >= fits.w ? fits.x : held(v.x, fits.x - fits.w / 2 + w / 2, fits.x + fits.w / 2 - w / 2), y: h >= fits.h ? fits.y : held(v.y, fits.y - fits.h / 2 + h / 2, fits.y + fits.h / 2 - h / 2) };
  };
  function setView(v) {
    view = clampView(v);
    const h = view.w * ratio();
    const at = `${(view.x - view.w / 2).toFixed(1)} ${(view.y - h / 2).toFixed(1)} ${view.w.toFixed(1)} ${h.toFixed(1)}`;
    under.setAttribute('viewBox', at);
    over.setAttribute('viewBox', at);
    // A name keeps its size on the glass, whatever the map does.
    over.style.setProperty('--lm-k', String((view.w / Math.max(1, size.w)).toFixed(3)));
  }
  const scale = () => (size.w ? size.w / view.w : 1);
  const toGlass = (x, y) => [(x - view.x + view.w / 2) * scale(), (y - view.y + (view.w * ratio()) / 2) * scale()];
  const toMap = (px, py) => [view.x - view.w / 2 + px / scale(), view.y - (view.w * ratio()) / 2 + py / scale()];
  const see = (x, y, w) => { goal = clampView({ x, y, w }); if (calm()) { setView(goal); goal = null; } wake(); };
  const all = () => { handled = false; see(fits.x, fits.y, wide()); };
  function zoom(k, px = size.w / 2, py = size.h / 2) {
    if (!view) return;
    handled = true;
    goal = null;
    const [x, y] = toMap(px, py);
    const w = held(view.w / k, 160, wide());
    const r = w / view.w;
    setView({ w, x: x + (view.x - x) * r, y: y + (view.y - y) * r });
    wake();
  }

  /* ---- the ground ---- */

  function drawGround() {
    const g = s('g');
    if (pic.kind === 'world') drawWorld(g); else drawPlace(g);
    ground?.remove();
    under.prepend(g);
    ground = g;
  }

  // A phone on its side sees far to the left and right of the map.
  const wideRect = () => ({ x: fits.x - fits.w * 5, y: fits.y - fits.h * 3, width: fits.w * 10, height: fits.h * 6 });
  function drawPlace(g) {
    const [beyond, floor, tone, edge, path] = LOOKS[pic.ground] || LOOKS.grass;
    const R = dice(`look:${pic.ground}:${pic.rooms[0]?.seed}`);
    const { x, y, w, h } = { x: fits.x - fits.w * 1.5, y: fits.y - fits.h * 1.5, w: fits.w * 3, h: fits.h * 3 };
    g.append(s('rect', { ...wideRect(), fill: beyond }));
    const walls = ['hall', 'stone', 'temple', 'crypt', 'cave', 'lava', 'ship'].includes(pic.ground);
    if (!walls) for (let i = 0; i < 34; i += 1) g.append(s('ellipse', { cx: Math.round(x + R() * w), cy: Math.round(y + R() * h), rx: Math.round(60 + R() * 170), ry: Math.round(40 + R() * 100), fill: i % 2 ? edge : floor, opacity: 0.12 }));
    const ways = s('g', { class: 'lm-ways' });
    for (const v of pic.ways) {
      const d = `M${v.x1},${v.y1}L${v.x2},${v.y2}`;
      ways.append(s('path', { d, stroke: edge, 'stroke-width': v.door ? 74 : 86, 'stroke-linecap': 'butt', fill: 'none', opacity: v.door ? 0.9 : 1 }), s('path', { d, stroke: path, 'stroke-width': v.door ? 52 : 64, 'stroke-linecap': 'butt', fill: 'none' }));
      if (v.door) { const a = (Math.atan2(v.y2 - v.y1, v.x2 - v.x1) * 180) / Math.PI; ways.append(s('g', { transform: `translate(${v.x2} ${v.y2}) rotate(${a})` }, s('rect', { x: -7, y: -30, width: 14, height: 60, rx: 3, fill: '#7d5430', stroke: '#3b2610', 'stroke-width': 3 }), s('circle', { cx: -1, cy: 17, r: 4, fill: '#e3bd55' }))); }
    }
    const halos = s('g');
    const floors = s('g');
    for (const r of pic.rooms) {
      const pts = wallOf(r);
      const body = s('g', { class: r.hidden ? 'is-hidden' : null });
      // Drawn faintly, it would let the way under it show through.
      if (r.hidden) floors.append(s('path', { d: shut(pts), fill: beyond }));
      for (const [k, o] of [[1.16, 0.1], [1.1, 0.16], [1.05, 0.28]]) halos.append(s('path', { d: shut(larger(pts, r.x, r.y, k)), fill: walls ? floor : edge, opacity: o * (r.hidden ? 0.5 : 1) }));
      const d = shut(pts);
      body.append(s('path', { d, fill: floor, stroke: edge, 'stroke-dasharray': r.guess ? '26 16' : null, 'stroke-width': walls ? 13 : 4, 'stroke-linejoin': 'round' }));
      for (let i = 0; i < 5; i += 1) { const a = R() * 6.28; body.append(s('ellipse', { cx: Math.round(r.x + Math.cos(a) * r.w * 0.22), cy: Math.round(r.y + Math.sin(a) * r.h * 0.2), rx: Math.round(r.w * (0.08 + R() * 0.13)), ry: Math.round(r.h * (0.07 + R() * 0.1)), fill: tone, opacity: 0.5 })); }
      // Boards or flags, where hands made the floor. A ship has boards as well.
      if (walls && !['cave', 'lava'].includes(pic.ground)) {
        const boards = ['hall', 'ship'].includes(pic.ground);
        let lines = '';
        const ins = (px, py) => inside([px, py], pts);
        for (let yy = r.y - r.h / 2; yy < r.y + r.h / 2; yy += boards ? 26 : 52) {
          for (let xx = r.x - r.w / 2; xx < r.x + r.w / 2; xx += 52) {
            if (ins(xx, yy) && ins(xx + 52, yy)) lines += `M${xx},${yy}h52`;
            const off1 = boards ? (Math.round(yy / 26) % 3) * 52 : (Math.round(yy / 52) % 2) * 26;
            if ((!boards || Math.round(xx / 52) % 3 === 0) && ins(xx + off1, yy) && ins(xx + off1, yy + (boards ? 26 : 52))) lines += `M${xx + off1},${yy}v${boards ? 26 : 52}`;
          }
        }
        body.append(s('path', { d: lines, stroke: edge, 'stroke-width': 1.6, opacity: 0.34, fill: 'none' }));
      }
      if (r.grid) body.append(feetOf(r));
      if (pic.ground === 'lava') body.append(s('path', { class: 'lm-glimmer', d: `M${r.x - r.w * 0.34},${r.y + r.h * 0.2}C${r.x - r.w * 0.1},${r.y - r.h * 0.04} ${r.x + r.w * 0.08},${r.y + r.h * 0.34} ${r.x + r.w * 0.36},${r.y + r.h * 0.1}`, stroke: '#f08a24', 'stroke-width': 13, fill: 'none', 'stroke-linecap': 'round' }));
      floors.append(body);
    }
    g.append(halos, ways, floors);
    for (const d of pic.decor) g.append(drawing(d.draw, { transform: `translate(${d.x} ${d.y}) scale(${d.s})` }));
    if (pic.grid) g.append(squares(pic.grid, pic.hid || ''));
  }

  /** Lines every 5 feet over a room whose true size is known. */
  function feetOf(r) {
    const step = r.grid * FOOT;
    const [a, b] = [r.w / 2, r.h / 2];
    if (r.poly) {
      // A wall that goes in and out: the squares whose middle lies inside it.
      const wall = wallOf(r);
      let d = '';
      for (let y = -b; y < b; y += step) for (let x = -a; x < a; x += step) if (inside([r.x + x + step / 2, r.y + y + step / 2], wall)) d += `M${r.x + x},${r.y + y}h${step}v${step}h${-step}z`;
      return s('path', { class: 'lm-feet', d, fill: 'none', stroke: '#f4ead2', 'stroke-width': 1.5, opacity: 0.42 });
    }
    const reach = (at, along, across) => (r.shape === 'round' ? across * Math.sqrt(Math.max(0, 1 - (at / along) ** 2)) : across);
    let d = '';
    for (let x = step - a; x < a - 1; x += step) { const y = Math.round(reach(x, a, b)); d += `M${r.x + x},${r.y - y}V${r.y + y}`; }
    for (let y = step - b; y < b - 1; y += step) { const x = Math.round(reach(y, b, a)); d += `M${r.x - x},${r.y + y}H${r.x + x}`; }
    return s('path', { class: 'lm-feet', d, fill: 'none', stroke: '#f4ead2', 'stroke-width': 1.5, opacity: 0.42 });
  }

  /* ---- the squares of a fight: core/grid.js ---- */

  /** The squares that `is` says, as one path: what lies side by side is one piece. */
  function patch({ w, h }, is, attrs) {
    let d = '';
    for (let y = 0; y < h; y += 1) {
      for (let x = 0; x < w; x += 1) {
        let n = 0;
        while (x + n < w && is(y * w + x + n)) n += 1;
        if (n) { d += `M${x * SQ},${y * SQ}h${n * SQ}v${SQ}h${-n * SQ}z`; x += n; }
      }
    }
    return d ? s('path', { d, ...attrs }) : null;
  }
  const SIGNS = { f: ['embers', 0.8], w: ['web', 0.62] };
  function squares(grid, hid) {
    const { w, h, cells, high } = grid;
    const g = s('g', { class: 'lm-squares' });
    const add = (...n) => g.append(...n.filter(Boolean));
    const is = (...ch) => (i) => ch.includes(cells[i]);
    const level = (i) => high.charCodeAt(i) - 103;
    const all = new Set([...high].map((c) => c.charCodeAt(0) - 103));
    const open = (i) => cells[i] !== ' ' && cells[i] !== '#';
    // Higher is lighter, and lower is darker.
    for (const n of all) if (n) add(patch(grid, (i) => open(i) && level(i) === n, { fill: n > 0 ? '#fff6dc' : '#0b0806', opacity: Math.min(0.5, n > 0 ? 0.1 + n * 0.08 : 0.2 - n * 0.1) }));
    for (const [ch, fill, opacity] of [['#', '#0f0c0b', 0.62], ['~', '#2f78a8', 0.42], ['i', '#e4f5ff', 0.6], ['l', '#f0661e', 0.72], ['f', '#f08a24', 0.42], ['s', '#9a9ea4', 0.86], ['w', '#e4e7ec', 0.2], ['^', '#1b130c', 0.22], ['o', '#1b130c', 0.14], ['T', '#1b130c', 0.26]]) add(patch(grid, is(ch), { fill, opacity, class: ch === 'l' ? 'lm-glimmer' : null }));
    let [lines, rough, rungs, low, thick] = ['', '', '', '', ''];
    const cliffs = new Map();
    for (let i = 0; i < cells.length; i += 1) {
      const [x, y] = [(i % w) * SQ, Math.floor(i / w) * SQ];
      if (!open(i)) continue;
      lines += `M${x},${y}h${SQ}v${SQ}h${-SQ}z`;
      if (cells[i] === ',') rough += `M${x + 9},${y + 27}l4,-7l4,7M${x + 22},${y + 17}l4,-7l4,7M${x + 25},${y + 33}l3,-6l3,6`;
      if (cells[i] === '^') rungs += `M${x + 6},${y + 10}h28M${x + 6},${y + 20}h28M${x + 6},${y + 30}h28`;
      if (cells[i] === 'o') low += `M${x + 5},${y + 5}h30v30h-30z`;
      if (cells[i] === 'T') thick += `M${x + 20},${y + 5}a15,15 0 1 0 .1,0z`;
      for (const [j, d] of [[i + 1, `M${x + SQ},${y}v${SQ}`], [i + w, `M${x},${y + SQ}h${SQ}`]]) {
        if (j >= cells.length || (j === i + 1 && j % w === 0) || !open(j) || level(i) === level(j)) continue;
        const k = Math.min(3, Math.abs(level(i) - level(j)));
        cliffs.set(k, (cliffs.get(k) || '') + d);
      }
      const sign = SIGNS[cells[i]];
      if (sign) add(drawing(sign[0], { transform: `translate(${x + 20} ${y + 20}) scale(${sign[1]})` }));
    }
    add(s('path', { class: 'lm-lines', d: lines }), rough && s('path', { class: 'lm-rough', d: rough }), rungs && s('path', { class: 'lm-rungs', d: rungs }), low && s('path', { class: 'lm-low', d: low }), thick && s('path', { class: 'lm-thick', d: thick }));
    for (const [k, d] of cliffs) add(s('path', { class: 'lm-cliff', d, 'stroke-width': 1.5 + k * 2 }));
    add(patch(grid, is(' '), { fill: '#0b0d13' }), hid && patch(grid, (i) => hid[i] === '1', { class: 'lm-hid' }));
    for (const [x, y, n] of tops(grid, level, open)) add(s('text', { class: 'lm-high', x, y, 'text-anchor': 'middle' }, `${n > 0 ? '+' : '\u2212'}${Math.abs(n) * 5} ft`));
    return g;
  }
  /** Where to write how high it is: once on each piece of the same height, near its middle. */
  function tops({ w, h }, level, open) {
    const done = new Set();
    const out = [];
    for (let i = 0; i < w * h; i += 1) {
      const n = level(i);
      if (!n || done.has(i) || !open(i)) continue;
      const piece = [i];
      done.add(i);
      for (let at = 0; at < piece.length; at += 1) {
        const p = piece[at];
        for (const q of [p % w ? p - 1 : -1, (p + 1) % w ? p + 1 : -1, p - w, p + w]) if (q >= 0 && q < w * h && !done.has(q) && open(q) && level(q) === n) { done.add(q); piece.push(q); }
      }
      if (piece.length < 2) continue;
      const mid = [0, 1].map((k) => piece.reduce((sum, p) => sum + (k ? Math.floor(p / w) : p % w), 0) / piece.length);
      const best = piece.sort((a, b) => Math.hypot(a % w - mid[0], Math.floor(a / w) - mid[1]) - Math.hypot(b % w - mid[0], Math.floor(b / w) - mid[1]))[0];
      out.push([(best % w + 0.5) * SQ, (Math.floor(best / w) + 0.64) * SQ, n]);
    }
    return out;
  }
  /** Squares that mean something now: where somebody can walk, and what a blast covers. */
  function drawMarks() {
    under.querySelector('.lm-marks')?.remove();
    if (!pic.grid || !pic.marks?.length) return;
    const g = s('g', { class: 'lm-marks' });
    for (const m of pic.marks) { const on = new Set(m.squares.map(([x, y]) => y * pic.grid.w + x)); const p = patch(pic.grid, (i) => on.has(i), { class: `lm-mark is-${m.as}` }); if (p) g.append(p); }
    if (crowd) under.insertBefore(g, crowd); else under.append(g);
  }

  function drawWorld(g) {
    const sea = s('radialGradient', { id: 'lm-sea', gradientUnits: 'userSpaceOnUse', cx: fits.x, cy: fits.y, r: fits.w * 0.72 }, s('stop', { offset: '0', 'stop-color': '#8fc3cf' }), s('stop', { offset: '.55', 'stop-color': '#5b93bd' }), s('stop', { offset: '1', 'stop-color': '#3a62a8' }));
    g.append(s('defs', {}, sea), s('rect', { ...wideRect(), fill: 'url(#lm-sea)' }));
    const R = dice('sea');
    let waves = '';
    for (let i = 0; i < 130; i += 1) { const [a, b] = [fits.x + (R() - 0.5) * fits.w * 1.1, fits.y + (R() - 0.5) * fits.h * 1.1]; waves += `M${Math.round(a)},${Math.round(b)}q9,-8 18,0t18,0`; }
    g.append(s('path', { class: 'lm-waves', d: waves, stroke: '#e5f3f7', 'stroke-width': 2, fill: 'none', opacity: 0.35, 'stroke-linecap': 'round' }));
    const at = new Map(pic.lands.map((l) => [l.id, l]));
    for (const r of pic.roads) {
      const [a, b] = [at.get(r.a), at.get(r.b)];
      if (!a || !b) continue;
      const [mx, my] = [(a.x + b.x) / 2 + (b.y - a.y) * 0.16, (a.y + b.y) / 2 - (b.x - a.x) * 0.16];
      const d = `M${a.x},${a.y}Q${Math.round(mx)},${Math.round(my)} ${b.x},${b.y}`;
      g.append(s('path', { d, stroke: '#eaf6fa', 'stroke-width': 16, opacity: 0.22, fill: 'none', 'stroke-linecap': 'round' }), s('path', { class: 'lm-stream', d, stroke: '#fff', 'stroke-width': 5, 'stroke-dasharray': '30 26', fill: 'none', 'stroke-linecap': 'round', opacity: 0.9 }));
    }
    const says = (r) => { const [a, b] = [at.get(r.a), at.get(r.b)]; if (r.miles && a && b) { const [x, y] = [(a.x + b.x) / 2 + (b.y - a.y) * 0.08, (a.y + b.y) / 2 - (b.x - a.x) * 0.08].map(Math.round); g.append(s('text', { class: 'lm-miles', x, y, 'text-anchor': 'middle' }, r.miles === 1 ? '1 mile' : `${r.miles.toLocaleString('en-US')} miles`)); } };
    for (const l of pic.lands) {
      const pts = blob({ seed: l.seed, x: l.x, y: l.y, w: l.w, h: l.h, n: 84 });
      const [light, deep] = LANDS[l.terrain] || LANDS.forest;
      const body = s('g', { class: l.hidden ? 'is-hidden' : null });
      for (const [k, o] of [[1.28, 0.16], [1.18, 0.22], [1.09, 0.34]]) body.append(s('path', { d: shut(larger(pts, l.x, l.y, k)), fill: '#d6edf2', opacity: o }));
      body.append(s('path', { d: shut(pts.map(([a, b]) => [a + 7, b + 11])), fill: '#1f3350', opacity: 0.28 }));
      if (/^#[0-9a-f]{6}$/i.test(l.colour || '')) body.append(s('path', { class: 'lm-rule', d: shut(larger(pts, l.x, l.y, 1.03)), fill: 'none', stroke: l.colour, 'stroke-width': 13, opacity: 0.85 }));
      body.append(s('path', { d: shut(pts), fill: '#e9dfae', stroke: '#45402c', 'stroke-width': 4 }), s('path', { d: shut(larger(pts, l.x, l.y, 0.9)), fill: light }));
      const inner = blob({ seed: l.seed + 7, x: l.x - l.w * 0.05, y: l.y - l.h * 0.03, w: l.w * 0.56, h: l.h * 0.56, n: 48 });
      body.append(s('path', { d: shut(inner), fill: deep, opacity: 0.75 }), s('path', { d: shut(larger(inner, l.x, l.y, 0.6)), fill: deep, opacity: 0.6 }));
      const Q = dice(`relief:${l.seed}`);
      const marks = RELIEF[l.terrain] || RELIEF.forest;
      const spots = pic.things.filter((t) => t.kind === 'place' || t.kind === 'party').map((t) => [t.x, t.y]);
      const set = [];
      for (let i = 0; i < 60 && set.length < 13; i += 1) {
        const p = [l.x + (Q() - 0.5) * l.w * 0.8, l.y + (Q() - 0.5) * l.h * 0.8];
        if (!inside(p, larger(pts, l.x, l.y, 0.84)) || [...spots, ...set].some((o) => Math.hypot(o[0] - p[0], o[1] - p[1]) < 50) || (Math.abs(p[1] - l.y) < 26 && Math.abs(p[0] - l.x) < l.w * 0.3)) continue;
        set.push([...p, marks[Math.floor(Q() * marks.length)], 0.62 + Q() * 0.34]);
      }
      set.sort((a, b) => a[1] - b[1]).forEach(([a, b, name, k]) => body.append(drawing(name, { transform: `translate(${Math.round(a)} ${Math.round(b)}) scale(${k.toFixed(2)})` })));
      g.append(body);
    }
    pic.roads.forEach(says);
  }

  /* ---- who and what stands there ---- */

  const isToken = (t) => ['hero', 'person', 'foe'].includes(t.kind);
  function bodyOf(t) {
    const g = s('g', { class: `lm-thing is-${t.kind}${t.hidden ? ' is-hidden' : ''}${t.fallen ? ' is-fallen' : ''}${t.now ? ' is-now' : ''}${t.up ? ' is-up' : ''}${mine(t) ? ' is-mine' : ''}` });
    if (t.draw === 'river') {
      const d = `M0,${-fits.h}C90,${-fits.h * 0.6} -80,${-fits.h * 0.3} 0,0C80,${fits.h * 0.3} -90,${fits.h * 0.6} 0,${fits.h}`;
      g.append(s('path', { d, stroke: '#cfc094', 'stroke-width': 132, fill: 'none', opacity: 0.7 }), s('path', { d, stroke: '#3c7ea4', 'stroke-width': 108, fill: 'none' }), s('path', { class: 'lm-stream', d, stroke: '#a7d8ea', 'stroke-width': 5, 'stroke-dasharray': '44 60', fill: 'none', 'stroke-linecap': 'round', opacity: 0.8 }));
      return g;
    }
    const inner = s('g', { class: 'lm-body', transform: `scale(${t.big || 1})` });
    if (isToken(t)) {
      const r = 27;
      inner.append(s('ellipse', { cx: 3, cy: 22, rx: 27, ry: 10, fill: '#000', opacity: 0.32 }), s('circle', { r, class: 'lm-coin' }));
      const src = t.pic || (t.cls && /^[a-z]+$/.test(t.cls) ? `./assets/art/class/${t.cls}.png` : null);
      if (src) inner.append(s('image', { href: src, x: -19, y: -19, width: 38, height: 38, class: t.pic ? 'lm-face' : 'lm-crest', preserveAspectRatio: 'xMidYMid slice' }));
      else if (t.kind === 'foe') inner.append(s('path', { d: 'M-13,-3C-13,-17 13,-17 13,-3C13,4 9,5 8,9L8,14L-8,14L-8,9C-9,5 -13,4 -13,-3Z', fill: '#f4ead7' }), s('circle', { cx: -5, cy: -2, r: 3.6, fill: '#5b120d' }), s('circle', { cx: 5, cy: -2, r: 3.6, fill: '#5b120d' }));
      else inner.append(s('text', { class: 'lm-letter', y: 9, 'text-anchor': 'middle' }, (t.label || '?').charAt(0).toUpperCase()));
      inner.append(s('circle', { r, class: 'lm-rim' }));
    } else {
      inner.append(drawing(t.draw));
    }
    g.append(inner);
    return g;
  }
  // A thing in the room needs no name over it. On the DM's desk it says it when it is picked.
  const named = (t) => Boolean(t.label) && (isToken(t) || ['place', 'party', 'item', 'exit'].includes(t.kind) || t.kind === 'check');
  // Of a hero the first name does, as the table says it. A title alone is no name.
  const nameShown = (t) => {
    const all = String(t.label || '');
    if (t.kind !== 'hero' || all.length < 11) return all;
    const first = all.split(/\s+/).find((w) => w.length > 2 && !/^(?:the|sir|lady|lord|dame|old|young|captain|brother|sister|father|mother|master|prince|princess|king|queen)$/i.test(w)) || all;
    const twice = pic.things.filter((o) => o.kind === 'hero' && String(o.label || '').split(/\s+/).includes(first)).length > 1;
    return (twice ? all : first).slice(0, 16);
  };
  const edgeOf = (t) => (isToken(t) ? 27 * (t.big || 1) : t.kind === 'party' ? 30 : 22);
  const looksLike = (t) => JSON.stringify([t.kind, t.draw, t.big, t.hidden, t.fallen, t.now, t.up, t.label, t.pic?.length, t.cls]);

  function drawCrowd() {
    if (!crowd) { crowd = s('g', { class: 'lm-crowd' }); under.append(crowd); }
    if (!names) { names = s('g', { class: 'lm-names' }); over.append(names); }
    const here = new Set(pic.things.map((t) => t.id));
    for (const [id, b] of bodies) if (!here.has(id)) { b.g.remove(); b.name?.remove(); bodies.delete(id); }
    for (const t of pic.things) {
      let b = bodies.get(t.id);
      const like = looksLike(t);
      if (b && b.like !== like) { b.g.remove(); b.name?.remove(); } else if (b) { b.t = t; b.g.classList.toggle('is-mine', Boolean(mine(t))); go(b, t); continue; }
      const old = b;
      b = { g: bodyOf(t), t, like, x: old ? old.x : t.x, y: old ? old.y : t.y, phase: (t.x * 7 + t.y * 13) % 100 };
      if (old) go(b, t); else if (bodies.size && !calm()) b.g.classList.add('is-new');
      b.name = named(t) ? s('g', { class: `lm-name is-${t.kind}${t.hidden ? ' is-hidden' : ''}` }, s('text', { 'text-anchor': 'middle', y: edgeOf(t) }, nameShown(t))) : null;
      if (b.name) names.append(b.name);
      bodies.set(t.id, b);
    }
    // Whoever stands lower on the map stands in front. What lies on the floor is under all feet.
    const flat = (t) => (['river', 'pool', 'pit', 'rune', 'bridge', 'rug'].includes(t.draw) ? (t.draw === 'river' ? -3e4 : -1e4) : isToken(t) ? 1e4 : 0);
    [...bodies.values()].sort((a, b) => flat(a.t) + a.t.y - flat(b.t) - b.t.y).forEach((b) => crowd.append(b.g));
    over.querySelector('.lm-places')?.remove();
    const places = s('g', { class: 'lm-places' });
    for (const r of [...pic.rooms, ...pic.lands]) if (r.label) places.append(s('g', { class: `lm-place${pic.kind === 'world' ? ' is-land' : ''}${r.hidden ? ' is-hidden' : ''}`, transform: `translate(${r.x} ${pic.kind === 'world' ? r.y : r.y - r.h / 2 + 4})` }, s('text', { 'text-anchor': 'middle', y: 0 }, r.label)));
    over.prepend(places);
  }
  /**
   * Names keep their size on the glass, so from far away they would lie on each other and on whoever
   * stands beside. Each goes below its own or above it, and one with no place for it waits until
   * somebody looks closer. The player's own, and the one that is picked, always have theirs.
   */
  let lastNames = 0;
  function layNames() {
    if (!view || !size.w) return;
    const k = scale();
    const px = Math.max(13, 15 * k);
    const first = (b) => (mine(b.t) || b.t.id === picked ? 0 : b.t.kind === 'hero' || b.t.kind === 'party' ? 1 : b.t.kind === 'person' ? 2 : b.t.kind === 'place' ? 3 : 4);
    const coins = [...bodies.values()].filter((b) => isToken(b.t)).map((b) => { const [x, y] = toGlass(b.x, b.y); const r = edgeOf(b.t) * k; return [b, x - r, y - r, x + r, y + r]; });
    const set = [];
    for (const b of [...bodies.values()].filter((x) => x.name).sort((p, q) => first(p) - first(q) || p.y - q.y)) {
      const [x, y] = toGlass(b.x, b.y);
      const half = (b.name.textContent.length * px * 0.54) / 2 + 2;
      const edge = edgeOf(b.t) * k;
      const at = (up) => (up ? [x - half, y - edge - px * 1.25, x + half, y - edge - 1] : [x - half, y + edge + 1, x + half, y + edge + px * 1.25]);
      const free = (r) => !set.some((o) => r[0] < o[2] && o[0] < r[2] && r[1] < o[3] && o[1] < r[3]) && !coins.some(([o, ...c]) => o !== b && r[0] < c[2] && c[0] < r[2] && r[1] < c[3] && c[1] < r[3]);
      const up = !free(at(false)) && free(at(true));
      const shows = up || free(at(false)) || first(b) === 0;
      b.name.classList.toggle('is-up', up);
      b.name.classList.toggle('is-out', !shows);
      b.name.firstChild.setAttribute('y', up ? -edgeOf(b.t) : edgeOf(b.t));
      if (shows) set.push(at(up));
    }
  }
  function go(b, t) {
    if (b.t !== t) b.t = t;
    if (held1 === t.id) return;                 // it is in the hand, and stays there until that lets go
    const aim = b.to || [b.x, b.y];
    if (aim[0] === t.x && aim[1] === t.y) return;
    b.from = [b.x, b.y];
    b.to = [t.x, t.y];
    b.began = performance.now();
    b.takes = calm() || held1 === t.id ? 1 : held(Math.hypot(t.x - b.x, t.y - b.y) * 4.4, 500, 4200);
  }

  /** What somebody does by themselves, as a little way from where they stand. */
  function habit(does, t, p) {
    const k = t / 1000 + p;
    return does === 'patrol' ? [Math.sin(k * 0.5) * 62, Math.sin(k) * 15] : does === 'wander' ? [Math.sin(k * 0.37) * 34 + Math.sin(k * 0.83) * 14, Math.cos(k * 0.43) * 24] : does === 'guard' ? [Math.sin(k * 0.6) * 5, 0]
      : does === 'circle' ? [Math.cos(k * 0.8) * 52, Math.sin(k * 0.8) * 34] : does === 'dance' ? [Math.sin(k * 2.4) * 13, -Math.abs(Math.sin(k * 4.8)) * 12] : does === 'work' ? [0, Math.abs(Math.sin(k * 3.2)) * -5] : does === 'drift' ? [Math.sin(k * 0.3) * 24, Math.sin(k * 0.9) * 9 - 7] : [0, 0];
  }

  function placeAll(now) {
    const moves = pic.playing && !calm();
    for (const b of bodies.values()) {
      if (b.to) {
        const u = held((now - b.began) / b.takes, 0, 1);
        const e = u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;
        [b.x, b.y] = [b.from[0] + (b.to[0] - b.from[0]) * e, b.from[1] + (b.to[1] - b.from[1]) * e];
        b.walks = u < 1;
        if (u >= 1) b.to = null;
      }
      const [dx, dy] = moves && !b.walks && held1 !== b.t.id ? habit(b.t.does, now, b.phase) : [0, 0];
      // Steps: whoever walks bobs, as a figure that a hand walks over a table.
      const bob = b.walks && !calm() ? -Math.abs(Math.sin(now / 105)) * 7 : 0;
      b.now = [b.x + dx, b.y + dy];
      const at = `translate(${(b.x + dx).toFixed(1)} ${(b.y + dy + bob).toFixed(1)})`;
      if (b.at !== at) { b.at = at; b.g.setAttribute('transform', at); b.name?.setAttribute('transform', at); }
    }
    const ring = over.querySelector('.lm-ring');
    const b = picked && bodies.get(picked);
    if (ring && b) ring.setAttribute('transform', `translate(${b.now[0].toFixed(1)} ${b.now[1].toFixed(1)}) scale(${b.t.big || 1})`);
  }

  /* ---- light and weather ---- */

  let level = null;
  function paintDark(now) {
    if (!view || !pic || !size.w) return;
    const ctx = dark.getContext('2d');
    const k = dark.width / size.w;
    const rgb = (DARK[pic.light] || DARK.day)[0];
    const much = (DARK[pic.light] || DARK.day)[1] * dim;
    // Night falls, it does not switch on.
    level = level === null || calm() ? { rgb, much } : { rgb: rgb.map((v, i) => level.rgb[i] + (v - level.rgb[i]) * 0.1), much: level.much + (much - level.much) * 0.1 };
    ctx.clearRect(0, 0, dark.width, dark.height);
    if (off.has('light') || level.much < 0.01) return;
    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = `rgba(${level.rgb.map(Math.round).join(',')},${level.much.toFixed(3)})`;
    ctx.fillRect(0, 0, dark.width, dark.height);
    const lamps = [];
    for (const b of bodies.values()) {
      if (b.t.lit) lamps.push([...b.now, ['candles', 'rune', 'crystal'].includes(b.t.draw) ? 165 : 270, ['rune', 'portal', 'crystal'].includes(b.t.draw) ? '150,120,255' : '255,170,70']);
      else if (b.t.kind === 'hero' || b.t.kind === 'party') lamps.push([...b.now, 175, null]);
      else if (b.t.kind === 'place') lamps.push([...b.now, 46, '255,200,110']);
    }
    ctx.globalCompositeOperation = 'destination-out';
    const cone = (x, y, r, colour, a) => {
      const [px, py] = toGlass(x, y);
      const R = r * scale() * k;
      if (px * k < -R || py * k < -R || px * k > dark.width + R || py * k > dark.height + R) return;
      const g = ctx.createRadialGradient(px * k, py * k, 0, px * k, py * k, R);
      g.addColorStop(0, `rgba(${colour},${a})`);
      g.addColorStop(0.45, `rgba(${colour},${a * 0.62})`);
      g.addColorStop(1, `rgba(${colour},0)`);
      ctx.fillStyle = g;
      ctx.fillRect(px * k - R, py * k - R, 2 * R, 2 * R);
    };
    lamps.forEach(([x, y, r], i) => cone(x, y, r * (calm() ? 1 : 1 + Math.sin(now / 130 + i * 9) * 0.035 + Math.sin(now / 57 + i * 4) * 0.02), '0,0,0', 0.95));
    ctx.globalCompositeOperation = 'source-over';
    for (const [x, y, r, colour] of lamps) if (colour) cone(x, y, r * 0.72, colour, 0.2 * Math.min(1, level.much * 1.8));
  }

  const RAIN = { rain: 120, storm: 190, snow: 90, ash: 60, leaves: 26, fog: 9, none: 0 };
  function paintSky(now, dt) {
    const ctx = sky.getContext('2d');
    ctx.setTransform(sky.width / Math.max(1, size.w), 0, 0, sky.height / Math.max(1, size.h), 0, 0);
    ctx.clearRect(0, 0, size.w, size.h);
    const kind = off.has('sky') ? 'none' : pic.sky;
    const want = Math.round((RAIN[kind] || 0) * held((size.w * size.h) / 700000, 0.35, 1.6));
    while (drops.length < want) drops.push({ x: Math.random(), y: Math.random(), z: 0.5 + Math.random() * 0.5, p: Math.random() * 6.28 });
    drops.length = Math.min(drops.length, want);
    const wet = kind === 'rain' || kind === 'storm';
    ctx.lineWidth = 1.3;
    ctx.strokeStyle = 'rgba(205,228,245,.55)';
    if (wet) ctx.beginPath();
    for (const d of drops) {
      const still = calm();
      if (!still) {
        d.y += dt * (wet ? 1.5 : kind === 'fog' ? 0 : kind === 'leaves' ? 0.1 : 0.13) * d.z;
        d.x += dt * (wet ? (kind === 'storm' ? -0.34 : -0.1) : kind === 'fog' ? 0.016 * d.z : kind === 'leaves' ? 0.3 * d.z : Math.sin(now / 900 + d.p) * 0.03);
      }
      if (d.y > 1.05) { d.y = -0.05; d.x = Math.random() * 1.2; }
      if (d.x < -0.2) d.x += 1.4; if (d.x > 1.25) d.x -= 1.5;
      const [x, y] = [d.x * size.w, d.y * size.h];
      if (wet) { ctx.moveTo(x, y); ctx.lineTo(x + (kind === 'storm' ? -9 : -3) * d.z, y + 19 * d.z); } else if (kind === 'fog') {
        const r = size.w * (0.2 + d.z * 0.22);
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, 'rgba(224,232,238,.3)'); g.addColorStop(1, 'rgba(224,232,238,0)');
        ctx.fillStyle = g; ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
      } else {
        ctx.fillStyle = kind === 'snow' ? 'rgba(255,255,255,.9)' : kind === 'ash' ? (d.z > 0.8 ? 'rgba(255,150,70,.85)' : 'rgba(150,146,142,.75)') : 'rgba(178,130,56,.9)';
        ctx.beginPath(); ctx.ellipse(x, y, kind === 'leaves' ? 5 : 2.9 * d.z, kind === 'leaves' ? 2.3 : 2.9 * d.z, d.p + now / 700, 0, 6.28); ctx.fill();
      }
    }
    if (wet) ctx.stroke();
    if (kind === 'storm' && !calm() && Math.sin(now / 2300) > 0.995) { ctx.fillStyle = 'rgba(235,242,255,.28)'; ctx.fillRect(0, 0, size.w, size.h); }
    // A land of the world has weather of its own.
    if (pic.kind === 'world' && !off.has('sky')) for (const l of pic.lands) if (l.sky && l.sky !== 'none') cloud(ctx, l, now);
    paintParts(ctx, dt);
  }
  function cloud(ctx, l, now) {
    const [x, y] = toGlass(l.x + Math.sin(now / 5200 + l.seed) * l.w * 0.2, l.y - l.h * 0.24);
    const r = l.w * 0.13 * scale();
    ctx.fillStyle = l.sky === 'storm' ? 'rgba(92,98,122,.8)' : 'rgba(244,247,250,.82)';
    ctx.beginPath();
    for (const [a, b, k] of [[-1, 0.1, 0.72], [0, -0.22, 1], [1, 0.1, 0.78], [0, 0.26, 0.9]]) { ctx.moveTo(x + a * r + r * k, y + b * r); ctx.arc(x + a * r, y + b * r, r * k, 0, 6.28); }
    ctx.fill();
    if (l.sky === 'fog') return;
    ctx.strokeStyle = ctx.fillStyle = l.sky === 'snow' ? 'rgba(255,255,255,.95)' : 'rgba(62,112,176,.85)';
    ctx.lineWidth = Math.max(1, r * 0.06);
    for (let i = 0; i < 6; i += 1) {
      const fall = ((now / 900 + i * 0.37) % 1) * r * 1.3;
      const px = x + (i - 2.5) * r * 0.5;
      ctx.beginPath();
      if (l.sky === 'snow') { ctx.arc(px, y + r + fall, Math.max(1.2, r * 0.07), 0, 6.28); ctx.fill(); } else { ctx.moveTo(px, y + r * 0.9 + fall); ctx.lineTo(px - r * 0.07, y + r * 1.2 + fall); ctx.stroke(); }
    }
  }

  /* ---- what happens ---- */

  const COLOURS = { burst: ['#ffd56a', '#f08a24', '#c5382c', '#4a3c34'], fire: ['#ffd56a', '#f08a24', '#e0602a'], glow: ['#cfb6ff', '#8fd8ff', '#fff'], smoke: ['#8d9a7d', '#a7ae9b', '#6f7868'], dart: ['#e9e3d2'], water: ['#7fc4e3', '#4a93b8', '#d3ecf5'], dust: ['#b7a98e', '#98897a'], flash: ['#fff'], roar: ['#fff3d0'], shake: [] };
  function happen(f) {
    const many = calm() ? 0 : { burst: 60, fire: 46, glow: 40, smoke: 30, dart: 16, water: 54, dust: 40 }[f.kind] || 0;
    const colours = COLOURS[f.kind] || ['#fff'];
    for (let i = 0; i < many; i += 1) {
      const a = Math.random() * 6.28;
      const v = { burst: 240, fire: 46, glow: 54, smoke: 42, dart: 560, water: 190, dust: 30 }[f.kind] * (0.35 + Math.random() * 0.75);
      const spread = f.kind === 'dust' ? 420 : f.kind === 'fire' ? 54 : f.kind === 'smoke' ? 36 : 8;
      parts.push({ kind: f.kind, x: f.x + (Math.random() - 0.5) * spread, y: f.y + (Math.random() - 0.5) * spread * 0.6 - (f.kind === 'dust' ? 180 * Math.random() : 0), vx: Math.cos(a) * v, vy: Math.sin(a) * v * 0.7 - (['fire', 'smoke', 'glow'].includes(f.kind) ? 74 : 0) + (f.kind === 'dust' ? 130 : 0), t: 0, life: (f.kind === 'smoke' ? 3.4 : f.kind === 'dart' ? 0.55 : 1.3) * (0.6 + Math.random() * 0.7), r: f.kind === 'smoke' ? 24 : f.kind === 'dart' ? 2.5 : 4 + Math.random() * 6, c: colours[i % colours.length] });
    }
    if (['burst', 'flash', 'roar', 'glow'].includes(f.kind)) parts.push({ kind: 'ring', x: f.x, y: f.y, t: 0, life: 0.9, c: colours[0], flash: f.kind === 'flash' });
    if (f.kind === 'roar') [0.2, 0.4].forEach((wait) => parts.push({ kind: 'ring', x: f.x, y: f.y, t: -wait, life: 0.9, c: colours[0] }));
    if (['shake', 'burst', 'roar'].includes(f.kind) && !calm()) { stage.classList.remove('is-shaken'); void stage.offsetWidth; stage.classList.add('is-shaken'); }
  }
  function paintParts(ctx, dt) {
    parts = parts.filter((p) => { p.t += dt; return p.t < p.life; });
    for (const p of parts) {
      if (p.t < 0) continue;
      const u = p.t / p.life;
      if (p.kind === 'ring') {
        const [x, y] = toGlass(p.x, p.y);
        if (p.flash && u < 0.35) { ctx.fillStyle = `rgba(255,255,255,${0.75 * (1 - u / 0.35)})`; ctx.fillRect(0, 0, size.w, size.h); }
        ctx.globalAlpha = (1 - u) * 0.8; ctx.strokeStyle = p.c; ctx.lineWidth = 7 * (1 - u) * scale() + 1;
        ctx.beginPath(); ctx.arc(x, y, (30 + u * 300) * scale(), 0, 6.28); ctx.stroke();
      } else {
        p.x += p.vx * dt; p.y += p.vy * dt;
        if (p.kind !== 'dart') { p.vx *= 1 - dt * 1.6; p.vy *= 1 - dt * 1.2; }
        const [x, y] = toGlass(p.x, p.y);
        ctx.globalAlpha = (1 - u) * (p.kind === 'smoke' ? 0.35 : 0.95); ctx.fillStyle = p.c;
        if (p.kind === 'dart') { ctx.save(); ctx.translate(x, y); ctx.rotate(Math.atan2(p.vy, p.vx)); ctx.fillRect(-13 * scale(), -1.5, 26 * scale(), 3); ctx.restore(); } else { ctx.beginPath(); ctx.arc(x, y, p.r * (p.kind === 'smoke' ? 1 + u * 1.6 : 1 - u * 0.5) * scale(), 0, 6.28); ctx.fill(); }
      }
    }
    ctx.globalAlpha = 1;
  }

  /* ---- the clock ---- */

  function tick(now) {
    frame = 0;
    if (!node.isConnected || !pic) return;
    const dt = Math.min(0.1, (now - (last || now)) / 1000);
    last = now;
    measure();
    if (size.w && view) {
      if (goal) {
        const k = 1 - Math.exp(-dt * 3.2);
        setView({ x: view.x + (goal.x - view.x) * k, y: view.y + (goal.y - view.y) * k, w: view.w + (goal.w - view.w) * k });
        if (Math.abs(goal.w - view.w) < 2 && Math.hypot(goal.x - view.x, goal.y - view.y) < 2) { setView(goal); goal = null; }
      }
      placeAll(now);
      if (now - lastNames > 160) { lastNames = now; layNames(); }
      if (now - lastDark > 48) { lastDark = now; paintDark(now); }
      paintSky(now, dt);
    }
    if (busy()) wake();
  }
  // With nothing that moves, the picture rests and costs nothing.
  const busy = () => goal || parts.length || [...bodies.values()].some((b) => b.to) || (!calm() && (pic.playing || pic.sky !== 'none' || (pic.light !== 'day' && !onMove) || (level && Math.abs(level.much - (DARK[pic.light] || DARK.day)[1] * dim) > 0.01) || pic.lands.some((l) => l.sky && l.sky !== 'none')));
  function wake() { if (!frame && !globalThis.document?.hidden) { frame = requestAnimationFrame(tick); } }
  function measure() {
    const { clientWidth: w, clientHeight: h } = stage;
    if (w === size.w && h === size.h) return;
    const first = !size.w;
    size = { w, h };
    if (!w || !h) return;
    const k = Math.min(2, globalThis.devicePixelRatio || 1);
    [sky.width, sky.height] = [Math.round(w * k), Math.round(h * k)];
    [dark.width, dark.height] = [Math.max(1, Math.round(w / 3)), Math.max(1, Math.round(h / 3))];
    setView(first || !view || !handled ? { x: fits.x, y: fits.y, w: wide() } : view);
    if (follow && pic.look && !handled) goal = clampView(pic.look);
  }
  new ResizeObserver(() => wake()).observe(stage);
  const seen = () => wake();
  document.addEventListener('visibilitychange', seen);
  const stop = () => { cancelAnimationFrame(frame); frame = 0; document.removeEventListener('visibilitychange', seen); };

  /* ---- hands ---- */

  let held1 = null;
  const fingers = new Map();
  let started = null;
  const at = (e) => { const b = stage.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  const under1 = ([px, py]) => {
    const [x, y] = toMap(px, py);
    let best = null;
    for (const b of bodies.values()) {
      if (b.t.draw === 'river' || (only && !only(b.t))) continue;
      // On squares a press is for the square it is on, and not for whoever stands on the next one.
      if (pic.grid && isToken(b.t)) { const r = (b.t.big || 1) * 31.25; if (Math.max(Math.abs(b.now[0] - x), Math.abs(b.now[1] - y)) <= r) return b.t.id; continue; }
      const d = Math.hypot(b.now[0] - x, b.now[1] - y) - (['hero', 'person', 'foe'].includes(b.t.kind) ? 8 : 0);
      if (d < Math.max(32 * (b.t.big || 1), 20 / scale()) && (!best || d < best.d)) best = { d, id: b.t.id };
    }
    return best?.id || null;
  };
  stage.addEventListener('pointerdown', (e) => {
    if (e.button || !view) return;
    const p = at(e);
    fingers.set(e.pointerId, p);
    started = { p, v: view, id: fingers.size === 1 ? under1(p) : null, moved: false, gap: null, paints: Boolean(onPaint && painting()) && fingers.size === 1 };
    if (started.paints) onPaint(toMap(...p), true);
    if (fingers.size === 2) { const [a, b] = [...fingers.values()]; started.gap = Math.hypot(a[0] - b[0], a[1] - b[1]); held1 = null; }
    try { stage.setPointerCapture(e.pointerId); } catch { /* it is gone already */ }
  });
  stage.addEventListener('pointermove', (e) => {
    if (!started || !fingers.has(e.pointerId)) return;
    const p = at(e);
    fingers.set(e.pointerId, p);
    if (fingers.size >= 2 && started.gap) {
      const [a, b] = [...fingers.values()];
      const gap = Math.hypot(a[0] - b[0], a[1] - b[1]);
      zoom(gap / started.gap, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      started.gap = gap;
      started.moved = true;
      return;
    }
    if (started.paints) { started.moved = true; onPaint(toMap(...p), false); return; }
    const [dx, dy] = [p[0] - started.p[0], p[1] - started.p[1]];
    if (!started.moved && Math.hypot(dx, dy) < 7) return;
    started.moved = true;
    if (onMove && started.id) {
      held1 = started.id;
      const b = bodies.get(held1);
      if (b) { [b.x, b.y] = toMap(...p); b.to = null; placeAll(performance.now()); }
      return;
    }
    handled = true;
    goal = null;
    setView({ ...view, x: started.v.x - dx / scale(), y: started.v.y - dy / scale() });
    wake();
  });
  const up = (e) => {
    if (!fingers.delete(e.pointerId) || !started) return;
    const { moved, id, paints } = started;
    if (!fingers.size) started = null; else { const [p] = fingers.values(); started = { p, v: view, id: null, moved: true, gap: null }; return; }
    if (paints) onPaint(null, false);
    if (paints || e.type === 'pointercancel') { held1 = null; return; }
    if (held1) { const b = bodies.get(held1); const was1 = held1; if (b) onMove(was1, Math.round(b.x), Math.round(b.y)); held1 = null; return; }
    if (!moved && onPick) onPick(id, toMap(...at(e)).map(Math.round));
  };
  stage.addEventListener('pointerup', up);
  stage.addEventListener('pointercancel', up);
  stage.addEventListener('wheel', (e) => { e.preventDefault(); zoom(Math.exp(-held(e.deltaY, -240, 240) * 0.0022), ...at(e)); }, { passive: false });
  stage.addEventListener('keydown', (e) => {
    const step = view ? view.w * 0.12 : 0;
    const to = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
    if (to) { handled = true; goal = null; setView({ ...view, x: view.x + to[0], y: view.y + to[1] }); wake(); } else if (e.key === '+' || e.key === '=') zoom(1.3); else if (e.key === '-') zoom(1 / 1.3); else if (e.key === '0') all(); else if (e.key === 'Enter' && onEnter && view) onEnter([view.x, view.y].map(Math.round)); else return;
    e.preventDefault();
    e.stopPropagation();
  });

  function pick(id) {
    picked = id && bodies.has(id) ? id : null;
    over.querySelector('.lm-ring')?.remove();
    if (picked) over.append(s('circle', { class: 'lm-ring', r: 37 }));
    if (pic) { placeAll(performance.now()); layNames(); }
  }

  /** Draw this picture. The same map goes on from where it is: who has moved walks there. */
  function draw(next) {
    pic = { rooms: [], ways: [], lands: [], roads: [], decor: [], things: [], fx: [], ...next };
    const [x0, y0, x1, y1] = pic.box || [0, 0, 1600, 1000];
    const now = { w: x1 - x0, h: y1 - y0, x: (x0 + x1) / 2, y: (y0 + y1) / 2 };
    const other = now.w !== fits.w || now.h !== fits.h || now.x !== fits.x || now.y !== fits.y;
    fits = now;
    const like = JSON.stringify([pic.kind, pic.ground, pic.box, pic.rooms, pic.ways, pic.lands.map(({ sky: _, ...l }) => l), pic.roads, pic.decor, pic.grid, pic.hid]);
    if (like !== was) { was = like; drawGround(); }
    drawCrowd();
    drawMarks();
    pick(picked);
    node.dataset.kind = pic.kind;
    title.hidden = !pic.title;
    title.textContent = pic.title || '';
    const words = pic.say?.text || '';
    said.hidden = !words;
    if (said.dataset.says !== `${pic.say?.n || 0}`) { said.dataset.says = `${pic.say?.n || 0}`; said.replaceChildren(...[pic.say?.name ? el('strong', {}, pic.say.name) : null, words ? el('p', {}, words) : null].filter(Boolean)); }
    stage.setAttribute('aria-label', `${pic.title || label}. ${[...new Set(pic.things.filter((t) => t.label).map((t) => t.label))].slice(0, 30).join(', ')}`);
    // A blast that went off before this screen came is over.
    const top = Math.max(0, ...pic.fx.map((f) => f.n));
    if (lastFx === 0 && !draw.was) lastFx = top;
    if (top < lastFx) lastFx = 0;
    for (const f of pic.fx) if (f.n > lastFx) happen(f);
    lastFx = Math.max(lastFx, top);
    draw.was = true;
    measure();
    const look = JSON.stringify(pic.look || null);
    if (size.w && (other || look !== lastLook)) {
      if (follow) { handled = false; if (pic.look) see(pic.look.x, pic.look.y, pic.look.w); else see(fits.x, fits.y, wide()); } else if (other && !handled) setView({ x: fits.x, y: fits.y, w: wide() });
    }
    lastLook = look;
    if (size.w) { placeAll(performance.now()); layNames(); paintDark(performance.now()); paintSky(performance.now(), 0); }
    wake();
  }

  return { node, draw, pick, see, all, wake, stop, get view() { return view; } };
}
