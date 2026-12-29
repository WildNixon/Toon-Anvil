/**
 * WHO KNOWS WHOM - a few people and factions as a web, and the same in words.
 *
 * One of them is in the middle, with whoever is one step away, or two. A tap on
 * a name puts that one in the middle; 500 names at once would tell nobody
 * anything. The list beside the picture says every tie that is drawn, and those
 * of the middle that did not fit. It is what a keyboard and a screen reader
 * use: the picture is hidden from them.
 *
 * What a tie is, who sees one and where each stands is all core/ties.js. A
 * feeling is a sign on the line and a word in the list, and a colour on top.
 *
 * It lies over the screen it was opened from, so that a redraw of that one does
 * not take it away. The DM writes ties here too; a player is given no button.
 */

import { el, toast } from '../core/store.js';
import { db } from '../core/db.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { activeCampaign } from '../core/campaign.js';
import { logOf } from '../core/events.js';
import {
  NAME_WIDE, OFFERED, PARTY, WORDS_LONG, mostKnown, near, newTie, otherEnd, place, readWorld, removeTie, saveTie,
} from '../core/ties.js';
import { askSheet, loadSheet, tabRound } from './kit.js';
import { fit, s, textWidth } from './charts/frame.js';

export const FEELING = { 2: 'Love or loyalty', 1: 'Liking', 0: 'No strong feeling', [-1]: 'Dislike', [-2]: 'Hate' };
const SIGN = { 2: '++', 1: '+', 0: '', [-1]: '−', [-2]: '−−' };
export const FROM = { text: 'From your notes', standing: 'From how they stand', play: 'From play' };
const GROUPS = [['people', 'People'], ['factions', 'Factions'], ['heroes', 'Heroes']];
const R = 11;
const SHAPE = {
  people: (r) => s('circle', { r, class: 'web-shape' }),
  factions: (r) => s('rect', { x: -r, y: -r, width: 2 * r, height: 2 * r, rx: 3, class: 'web-shape' }),
  heroes: (r) => s('path', { d: `M0 ${-r - 2}L${r + 2} 0L0 ${r + 2}L${-r - 2} 0Z`, class: 'web-shape' }),
  party: (r) => s('path', { d: `M0 ${-r - 2}L${r + 2} ${r}H${-r - 2}Z`, class: 'web-shape' }),
  places: (r) => { const h = Math.max(4, r - 3); return s('rect', { x: -r - 5, y: -h, width: 2 * r + 10, height: 2 * h, rx: h, class: 'web-shape' }); },
};
export const KIND = { people: 'Person', factions: 'Faction', heroes: 'Hero', party: 'The party', places: 'Place' };
const more = (n) => n.toLocaleString();
const SOME = 60;          // ties between the others, before "Show all"

export const webStyles = () => loadSheet(new URL('./web.css', import.meta.url).href);

/** { campaign, world } as this seat may see it. */
async function read({ players, events }) {
  const [campaign, people, heroes] = await Promise.all([activeCampaign(), db.list('npcs'), db.list('characters')]);
  return { campaign, world: readWorld({ campaign, people, heroes, events, players }) };
}

/**
 * The picture of a few of them, `middle` at 0, 0: { layer, shown, w, h }, and
 * { top, high } for as much of it as has anybody in it. `who` and `ties` are
 * what near() gave, `tell` is told what is under the mouse. `secret` writes the
 * word on a line that only the DM sees, `spread` draws it wider or lower.
 */
export function webLayer({ world, middle, who, ties, dm, tell, secret = false, spread = { x: 1, y: 1 } }) {
  const nameOf = (k) => world.nodes.get(k).name;
  const at = new Map([...place(who)].map(([k, p]) => [k, { x: p.x * spread.x, y: p.y * spread.y }]));
  const names = new Map([...at.keys()].map((k) => [k, k === middle ? fit(nameOf(k), NAME_WIDE * 1.3, 13, 700) : fit(nameOf(k), NAME_WIDE, 13, 500)]));
  // How far from the middle of a node a line starts: past its shape, and past its name when it goes that way.
  const clear = (k, ux, uy) => {
    const half = textWidth(names.get(k), 13, 600) / 2 + 3;
    const under = uy > 0 && (14 * Math.abs(ux)) / uy < half ? Math.min(35 / uy, half / Math.max(Math.abs(ux), 0.001)) : 0;
    return Math.max(R + (k === middle ? 8 : 5), under);
  };
  const pairs = new Map();
  for (const t of ties) {
    const id = [t.a, t.b].sort().join('|');
    pairs.set(id, [...(pairs.get(id) || []), t]);
  }
  const lines = [...pairs.values()].map((some) => {
    // One line for two of them. What the DM wrote says more than what is known.
    const t = [...some].sort((x, y) => (y.from === 'tie') - (x.from === 'tie') || Math.abs(y.feeling) - Math.abs(x.feeling) || (x.key < y.key ? -1 : 1))[0];
    const [p, q] = [at.get(t.a), at.get(t.b)];
    const long = Math.hypot(q.x - p.x, q.y - p.y) || 1;
    const [ux, uy] = [(q.x - p.x) / long, (q.y - p.y) / long];
    let [from1, from2] = [clear(t.a, ux, uy), clear(t.b, -ux, -uy)];
    // Close together there is no room for that: the names lie over the line.
    if (from1 + from2 > long - 28) [from1, from2] = [R + 5, R + 5];
    const [x1, y1, x2, y2] = [p.x + ux * from1, p.y + uy * from1, q.x - ux * from2, q.y - uy * from2];
    const head = (x, y, d) => s('path', { class: 'web-arrow', d: `M${x} ${y}l${-d * (ux * 10 - uy * 5)} ${-d * (uy * 10 + ux * 5)}l${-d * uy * 10} ${d * ux * 10}Z` });
    const tone = t.feeling > 0 ? ' is-warm' : t.feeling < 0 ? ' is-cold' : '';
    const mark = SIGN[t.feeling];
    const along = (share) => ({ x: x1 + (x2 - x1) * share, y: y1 + (y2 - y1) * share });
    const free = [0.5, 0.4, 0.6, 0.3, 0.7].map(along)
      .find((m) => ![...at.values()].some((n) => Math.abs(n.x - m.x) < NAME_WIDE / 2 + 6 && m.y > n.y - 24 && m.y < n.y + 42)) || along(0.5);
    const g = s('g', { class: `web-tie${tone}` },
      s('line', { x1, y1, x2, y2, class: `web-line${tone}${Math.abs(t.feeling) === 2 ? ' is-strong' : ''}${t.from === 'tie' ? '' : ' is-known'}` }),
      some.some((x) => x.b === t.b || x.both) ? head(x2, y2, 1) : null,
      some.some((x) => x.b !== t.b || x.both) ? head(x1, y1, -1) : null,
      mark ? s('g', { class: 'web-mark', transform: `translate(${free.x} ${free.y})` }, s('circle', { r: 10 }), s('text', {}, mark)) : null,
      secret && some.every(isSecret) ? s('text', { class: 'web-secret', x: free.x, y: free.y + (mark ? 20 : 4) }, 'secret') : null,
      s('line', { x1, y1, x2, y2, class: 'web-hit' }));
    g.dataset.says = some.map((x) => `${sentence(world, x)} ${FEELING[x.feeling]}.${secret && isSecret(x) ? ' Only you can see this.' : ''}`).join(' ');
    g.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') tell(g.dataset.says); });
    return g;
  });
  const nodes = [...at].map(([k, p]) => {
    const x = world.nodes.get(k);
    const g = s('g', { class: `web-node${k === middle ? ' is-middle' : ''}${dm && !x.seen ? ' is-hidden' : ''}`, transform: `translate(${p.x} ${p.y})` },
      s('rect', { x: -NAME_WIDE / 2, y: -20, width: NAME_WIDE, height: 48, class: 'web-touch' }),
      SHAPE[x.kind](k === middle ? R + 3 : R), s('text', { y: k === middle ? 29 : 25 }, names.get(k)));
    g.dataset.key = k;
    g.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') tell(`${x.name}. ${KIND[x.kind]}, ${countOf(world, k)}.`); });
    return g;
  });
  const xs = [...at.values()].map((p) => Math.abs(p.x));
  const down = [...at.values()].map((p) => p.y);
  const ys = down.map(Math.abs);
  return { top: Math.min(...down) - 32, high: Math.max(...down) - Math.min(...down) + 72, layer: s('g', {}, lines, nodes), shown: [...at.keys()], w: 2 * Math.max(...xs) + NAME_WIDE + 8, h: 2 * Math.max(...ys) + 64 };
}

/** What the shapes and the lines of a picture mean, as list items: only those that are in it. */
export function webKey({ world, shown, ties, dm, secret = false }) {
  const used = new Set(shown.map((k) => world.nodes.get(k).kind));
  const small = (...bits) => s('svg', { width: 26, height: 18, viewBox: '-13 -9 26 18' }, bits);
  return [
    ...Object.keys(KIND).filter((k) => used.has(k)).map((k) => el('li', {}, small(SHAPE[k](5)), KIND[k])),
    dm && shown.some((k) => !world.nodes.get(k).seen)
      ? el('li', {}, small(s('g', { class: 'web-node is-hidden' }, SHAPE.people(6))), 'Hidden from players') : null,
    ...[[1, 'warm', '+ likes'], [-1, 'cold', '− dislikes']].filter(([d]) => ties.some((t) => Math.sign(t.feeling) === d))
      .map(([, tone, words]) => el('li', {}, small(s('line', { x1: -12, x2: 12, y1: 0, y2: 0, class: `web-line is-${tone}` })), words)),
    ties.some((t) => t.from !== 'tie') ? el('li', {}, small(s('line', { x1: -12, x2: 12, y1: 0, y2: 0, class: 'web-line is-known' })),
      dm ? 'Read from notes and play' : 'How they stand') : null,
    secret && ties.some(isSecret) ? el('li', {}, el('span', { class: 'web-secret' }, 'secret'), ' Only you see that tie') : null,
  ].filter(Boolean);
}

const countOf = (world, k) => { const n = (world.of.get(k) || []).length; return n === 1 ? '1 tie' : `${more(n)} ties`; };
const sentence = (world, t) => `${world.nodes.get(t.a).name} ${t.words} ${world.nodes.get(t.b).name}${t.both ? ', and the other way round' : ''}.`;
/** Written down by the DM, and not shown to the players. */
export const isSecret = (t) => t.from === 'tie' && !t.shown;

let open = null;

/** Open it with `at` ("people/npc-...") in the middle, or the best known. `after` runs when it is shut. */
export async function openWeb({ at = null, players = !session.isDm(), after = () => {} } = {}) {
  open?.(false);
  const from = document.activeElement;
  const dm = !players;
  let events = [];
  let campaign;
  let world;
  [, { campaign, world }] = await Promise.all([webStyles(), read({ players, events })]);
  open?.(false);                     // pressed twice
  const wide = matchMedia('(min-width: 900px)');
  let middle = at && world.nodes.has(at) ? at : mostKnown(world);
  let steps = wide.matches ? 2 : 1;
  let all = false;
  let wrote = false;

  const box = el('div', { class: 'web', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Who knows whom' });
  const shut = el('button', { class: 'act', onClick: () => close() }, 'Close');
  const bar = el('div', { class: 'web-bar' });
  const frame = el('div', { class: 'web-frame', 'aria-hidden': 'true' });
  const said = el('p', { class: 'web-said', role: 'status' });
  const key = el('ul', { class: 'web-key', 'aria-hidden': 'true' });
  const picture = el('div', { class: 'web-draw' }, frame, said, key);
  const list = el('div', { class: 'web-list', role: 'region', 'aria-label': 'The same in words', tabindex: '-1' });
  box.append(el('div', { class: 'web-head' }, el('h2', {}, 'Who knows whom'), shut), bar, el('div', { class: 'web-body' }, picture, list));

  const keys = (e) => {
    if (document.querySelector('.sheet-backdrop')) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    if (e.key === 'Tab') tabRound(e, box, 'button, select');
  };
  document.addEventListener('keydown', keys);
  const stop = live.subscribe(['campaigns', 'npcs', 'characters', 'table'], again);
  const view = dragging(frame, { tapped });
  const turned = () => draw();
  wide.addEventListener('change', turned);
  function close(back = true) {
    open = null;
    stop();
    wide.removeEventListener('change', turned);
    document.removeEventListener('keydown', keys);
    box.remove();
    if (back && from?.isConnected) from.focus({ preventScroll: true });
    if (wrote) after();
  }
  open = close;
  document.body.append(box);
  draw();
  shut.focus({ preventScroll: true });
  if (dm) {
    // The log can be long, and what was played is an extra: it comes when it comes.
    logOf(['npc_relationship']).then((got) => { events = got; if (got.length && open === close) again(); }, () => {});
  }

  async function again() {
    // Not read is not gone: what is drawn stands.
    const got = await read({ players, events }).catch(() => null);
    if (!got || open !== close) return;
    ({ campaign, world } = got);
    if (!world.nodes.has(middle)) middle = mostKnown(world);
    draw();
  }

  function put(next, focus = false) {
    middle = next;
    all = false;
    draw();
    list.scrollTop = 0;
    if (focus) list.focus({ preventScroll: true });
  }

  /** A tap in the picture: on a name, or on a line. */
  function tapped(target) {
    const node = target.closest?.('.web-node')?.dataset.key;
    if (node) { if (node !== middle) put(node); return; }
    const line = target.closest?.('.web-tie');
    for (const g of frame.querySelectorAll('.web-tie.is-lit')) g.classList.remove('is-lit');
    line?.classList.add('is-lit');
    tell(line ? line.dataset.says : '');
  }
  function tell(text) { said.textContent = text; }

  /* ---- all of it ---- */

  function draw() {
    const focus = box.contains(document.activeElement) ? document.activeElement.dataset.at : null;
    drawBar();
    const n = near(world, middle, { steps, most: wide.matches ? 48 : 24 });
    if (middle) drawPicture(n);
    picture.hidden = !middle;
    drawList(n);
    if (focus) box.querySelector(`[data-at="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }

  function drawBar() {
    const pick = el('select', { 'aria-label': 'In the middle', 'data-at': 'pick', onChange: () => put(pick.value) },
      GROUPS.map(([kind, label]) => {
        const some = [...world.nodes.values()].filter((x) => x.kind === kind && (dm || world.of.has(x.key)))
          .sort((a, b) => a.name.localeCompare(b.name));
        return some.length ? el('optgroup', { label }, some.map((x) => el('option', { value: x.key, selected: x.key === middle }, x.name))) : null;
      }), middle === PARTY || world.of.has(PARTY) ? el('option', { value: PARTY, selected: middle === PARTY }, 'The party') : null);
    if (!middle) pick.prepend(el('option', { value: '', selected: true, disabled: true }, 'Choose somebody'));
    const step = (n, label) => el('button', { type: 'button', 'aria-pressed': String(steps === n), 'data-at': `step${n}`,
      onClick: () => { steps = n; draw(); } }, label);
    const mayTie = dm && ['people', 'factions'].includes(world.nodes.get(middle)?.kind);
    bar.replaceChildren(...[pick, el('div', { class: 'seg', role: 'group', 'aria-label': 'How far' }, step(1, 'One step'), step(2, 'Two steps')),
      mayTie ? el('button', { class: 'act', 'data-at': 'add', onClick: () => addTie() }, 'Add a tie') : null].filter(Boolean));
  }

  /* ---- the picture ---- */

  function drawPicture({ steps: who, ties }) {
    const { layer, shown, w, h } = webLayer({ world, middle, who, ties, dm, tell });
    frame.replaceChildren(s('svg', {}, layer));
    view.hold(layer, `${middle}/${steps}`, { w, h });
    if (!said.textContent || said.dataset.for !== middle) tell('Tap a name to put it in the middle, or a line to read it.');
    said.dataset.for = middle;
    key.replaceChildren(...webKey({ world, shown, ties, dm }));
  }

  /* ---- the same in words ---- */

  function nameOf(k) { return world.nodes.get(k).name; }

  function row(t) {
    const name = (k) => (k === middle ? el('strong', {}, nameOf(k))
      : el('button', { class: 'web-name', 'data-at': `${t.key}>${k}`, title: 'Put in the middle', onClick: () => put(k, true) }, nameOf(k)));
    const note = [FEELING[t.feeling], FROM[t.from]];
    if (dm && t.from === 'tie') {
      note.push(!t.shown ? 'Only you can see this' : world.nodes.get(t.a).seen && world.nodes.get(t.b).seen ? 'Players can see this'
        : 'Players can see this once they see both');
    }
    return el('li', {}, el('div', {}, name(t.a), ` ${t.words} `, name(t.b), t.both ? ', and the other way round' : null,
      el('small', {}, note.filter(Boolean).join('. '))),
    dm && t.own ? el('button', { class: 'act ghost small', 'data-at': `change:${t.key}`, 'aria-label': `Change: ${sentence(world, t)}`,
      onClick: () => changeTie(t) }, 'Change') : null);
  }

  function drawList({ steps: who, ties, left }) {
    if (!middle) {
      list.replaceChildren(el('p', { class: 'empty' }, dm ? 'Nobody knows anybody yet. Choose somebody above, and add a tie.' : 'There is nothing here yet.'));
      return;
    }
    const own = [...(world.of.get(middle) || [])].sort((x, y) => (y.from === 'tie') - (x.from === 'tie') || nameOf(otherEnd(x, middle)).localeCompare(nameOf(otherEnd(y, middle))));
    const others = ties.filter((t) => t.a !== middle && t.b !== middle)
      .sort((x, y) => nameOf(x.a).localeCompare(nameOf(y.a)) || nameOf(x.b).localeCompare(nameOf(y.b)));
    const some = all ? others : others.slice(0, SOME);
    list.replaceChildren(...[
      el('h3', {}, `${nameOf(middle)}: ${countOf(world, middle)}`),
      own.length ? el('ul', {}, own.map(row)) : el('p', { class: 'muted' }, dm && middle !== PARTY ? 'No ties yet.' : 'Nothing is known yet.'),
      others.length ? el('h4', {}, 'Between the others') : null,
      others.length ? el('ul', {}, some.map(row)) : null,
      some.length < others.length ? el('button', { class: 'act ghost', 'data-at': 'all', onClick: () => { all = true; draw(); } }, `Show all ${more(others.length)}`) : null,
      left ? el('p', { class: 'muted' }, `${left === 1 ? '1 more is' : `${more(left)} more are`} within ${steps === 1 ? 'one step' : 'two steps'} and not in the picture. Put a name in the middle to see who is around it.`) : null,
    ].filter(Boolean));
  }

  /* ---- writing one ---- */

  async function addTie() {
    const holder = middle;
    const to = await askSheet(`Who does ${nameOf(holder)} know?`, (done) => {
      const pick = el('select', { 'aria-label': 'Who' }, GROUPS.map(([kind, label]) => {
        const some = [...world.nodes.values()].filter((x) => x.kind === kind && x.key !== holder).sort((a, b) => a.name.localeCompare(b.name));
        return some.length ? el('optgroup', { label }, some.map((x) => el('option', { value: x.key }, x.name))) : null;
      }));
      return el('div', { class: 'web-form' }, pick, el('button', { type: 'button', class: 'act sheet-act', disabled: !pick.options.length,
        onClick: () => done(pick.value) }, 'Next'));
    });
    if (to && world.nodes.has(to) && world.nodes.has(holder)) await tieSheet(holder, to, null);
  }
  function changeTie(t) { return tieSheet(t.holder, otherEnd(t, t.holder), t.own); }

  /** How the two are tied. It stays up, with what was typed, until that is saved. */
  async function tieSheet(holder, to, was) {
    const [me, other] = [world.nodes.get(holder), world.nodes.get(to)];
    const tie = was || newTie({ to: { kind: other.kind, id: other.id }, words: '' });
    const target = () => ({ kind: me.kind, rec: me.rec, campaign });
    const did = await askSheet(`${me.name} and ${other.name}`, (done) => {
      const input = el('input', { type: 'text', maxlength: String(WORDS_LONG), value: tie.words, 'aria-label': 'What it is', placeholder: 'brother of' });
      const words = () => input.value.trim() || '...';
      const ways = [['out', () => `${me.name} ${words()} ${other.name}`], ['in', () => `${other.name} ${words()} ${me.name}`], ['both', () => 'Both, each the other']]
        .map(([id, text]) => {
          const radio = el('input', { type: 'radio', name: 'web-way', value: id, checked: (tie.way || 'out') === id });
          const label = el('span', {});
          return { id, radio, say: () => { label.textContent = text(); }, row: el('label', { class: 'web-way' }, radio, label) };
        });
      const sayWays = () => ways.forEach((w) => w.say());
      input.addEventListener('input', sayWays);
      sayWays();
      const feel = el('select', { 'aria-label': 'Feeling' }, [2, 1, 0, -1, -2].map((n) => el('option', { value: String(n), selected: n === tie.feeling },
        `${SIGN[n]} ${FEELING[n]}`.trim())));
      let chose = Boolean(was);
      feel.addEventListener('change', () => { chose = true; });
      const seen = el('input', { type: 'checkbox', checked: tie.shown === true });
      const wrong = el('p', { class: 'form-err', role: 'alert' });
      const save = (label, act, cls = '') => el('button', { type: 'button', class: `act sheet-act${cls}`, onClick: async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        wrong.textContent = '';
        try { await act(); } catch (err) { btn.disabled = false; wrong.textContent = err.message || String(err); return; }
        done(true);
      } }, label);
      return el('div', { class: 'web-form' },
        el('div', {}, el('div', { class: 'web-ask' }, 'What is it?'), input, el('div', { class: 'web-offers' }, OFFERED.map(([text, n]) => el('button', { type: 'button', class: 'act ghost small',
          onClick: () => { input.value = text; if (!chose) feel.value = String(n); sayWays(); } }, text)))),
        el('fieldset', {}, el('legend', {}, 'Which way?'), ways.map((w) => w.row)),
        el('div', {}, el('div', { class: 'web-ask' }, 'With what feeling?'), feel),
        el('label', { class: 'web-way' }, seen, el('span', {}, 'Players can see this, once they see both')),
        wrong,
        save(was ? 'Save' : 'Add it', async () => {
          if (!input.value.trim()) throw new Error('Write what it is first.');
          await saveTie(target(), { ...tie, words: input.value.trim(), way: ways.find((w) => w.radio.checked).id, feeling: Number(feel.value), shown: seen.checked });
        }),
        was ? save('Remove this tie', () => removeTie(target(), was.id), ' ghost') : null);
    });
    if (!did) return;
    wrote = true;
    toast('Saved', 'ok');
    await again();
  }
}

/* ------------------------------------------------------------------ */
/* moving the picture about                                            */
/* ------------------------------------------------------------------ */

/**
 * As the map moves: one finger or the mouse drags, two fingers or the wheel
 * make it bigger. `tapped(target)` is told of a press that moved nothing.
 */
function dragging(frame, { tapped }) {
  let layer = null;
  let held = '';
  let [k, x, y] = [1, 0, 0];
  const apply = () => layer?.setAttribute('transform', `translate(${x} ${y}) scale(${k})`);
  const zoom = (cx, cy, by) => {
    const box = frame.getBoundingClientRect();
    const next = Math.min(4, Math.max(0.3, k * by));
    x = cx - box.left - ((cx - box.left - x) * next) / k;
    y = cy - box.top - ((cy - box.top - y) * next) / k;
    k = next;
    apply();
  };
  frame.addEventListener('wheel', (e) => { e.preventDefault(); zoom(e.clientX, e.clientY, 1.0015 ** -e.deltaY); }, { passive: false });

  const fingers = new Map();
  let press = null;              // where the first went down, and on what
  const middle = () => {
    const all = [...fingers.values()];
    const [a, b] = [all[0], all[1] || all[0]];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, apart: Math.hypot(a.x - b.x, a.y - b.y) || 1 };
  };
  frame.addEventListener('pointerdown', (e) => {
    if (e.button) return;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    press = fingers.size === 1 ? { x: e.clientX, y: e.clientY, target: e.target } : null;
    // Taken at once: nothing in here is a button, and a finger may leave the frame.
    try { frame.setPointerCapture(e.pointerId); } catch { /* made by a test */ }
  });
  frame.addEventListener('pointermove', (e) => {
    if (!fingers.has(e.pointerId)) return;
    if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 6) return;      // a tap that trembles
    press = null;
    const was = middle();
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const now = middle();
    x += now.x - was.x;
    y += now.y - was.y;
    if (fingers.size > 1) zoom(now.x, now.y, now.apart / was.apart); else apply();
  });
  const up = (e) => {
    fingers.delete(e.pointerId);
    const it = press;
    press = null;
    if (it && e.type === 'pointerup') tapped(it.target);
  };
  frame.addEventListener('pointerup', up);
  frame.addEventListener('pointercancel', up);
  return {
    /** Another drawing. The same one (`what`) drawn again stays where it was moved to. */
    hold(next, what, { w, h }) {
      layer = next;
      if (what !== held) {
        held = what;
        const [fw, fh] = [frame.clientWidth, frame.clientHeight];
        // All of it, unless the names would be too small to read: then it is dragged.
        k = Math.max(0.85, Math.min(1.25, fw / w, fh / h));
        [x, y] = [fw / 2, fh / 2];
      }
      apply();
    },
  };
}
