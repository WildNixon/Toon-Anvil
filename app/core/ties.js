/**
 * TIES - who knows whom: "brother of", "owes", "serves", "hates".
 *
 * WHERE ONE LIVES. On the person or the faction it was added to, as one of
 * that record's `ties`:
 *
 *   { id,        random ("tie-...")
 *     to: { kind, id },       'people', 'factions' or 'heroes', as in a link
 *     words,     as the DM writes them, up to WORDS_LONG letters
 *     way,       'out': the one it is on (owes) the other. 'in': the other
 *                (owes) this one. 'both': each the other
 *     feeling,   -2 to 2
 *     shown }    only `true` shows it to the players
 *
 * Not in a list of their own, for four reasons:
 *   secrecy   whoever may not read a record gets none of its ties, and the
 *             rule for the rest is one function: _ties_for in tools/table.py
 *   renames   a tie holds ids and never a name
 *   removals  with a record go its ties. One that leads to something removed
 *             is seen by nobody and is there again when that is put back
 *   backups   a backup and a copy as Markdown notes hold records whole, so
 *             both hold ties without a word about them
 * and 1,500 of them on the campaign would travel with each tap on a clock. A
 * hero can only be the other end: the hero's record is the player's.
 *
 * WHO SEES ONE is decided by the server: it is shown, and both ends are seen.
 *
 * WHAT IS KNOWN ALREADY is read and never written twice: a link in the texts of
 * a person or a faction (for the DM alone), how they stand with the party, and
 * what a hero did to that in play. There is no field for a person's faction;
 * "member of" is a tie like any other.
 *
 * near() and place() decide what the picture shows, and where. Nothing in here
 * draws: ui/web.js does.
 */

import { LINK } from './store.js';
import { castOf, changeCampaign } from './campaign.js';
import { changeRecord } from './db.js';
import { standingWords } from './regard.js';
import { clampRepute } from '../modes/shop/pricing.js';

export const WORDS_LONG = 60;
/** What is offered, each with the feeling it usually comes with. */
export const OFFERED = [['member of', 0], ['serves', 0], ['leads', 0], ['owes', 0], ['brother of', 1], ['married to', 2],
  ['friend of', 1], ['protects', 1], ['rival of', -1], ['fears', -1], ['hates', -2]];
export const PARTY = 'party/party';

const ENDS = ['people', 'factions', 'heroes'];
const LETTERS = 'abcdefghijkmnpqrstuvwxyz23456789';
const newId = () => `tie-${[...crypto.getRandomValues(new Uint8Array(10))].map((b) => LETTERS[b % 32]).join('')}`;
const clamp = (v) => Math.max(-2, Math.min(2, Math.round(Number(v)) || 0));
const say = (v) => (typeof v === 'string' ? v : '');

export const newTie = (fields) => ({ id: newId(), way: 'out', feeling: 0, shown: false, ...fields });

/** The ties a record holds that can be read, whatever a damaged file has. */
export const tiesOf = (rec) => (Array.isArray(rec?.ties) ? rec.ties : [])
  .filter((t) => t && typeof t === 'object' && t.to && ENDS.includes(t.to.kind) && typeof t.to.id === 'string');

/* ------------------------------------------------------------------ */
/* changing them                                                       */
/* ------------------------------------------------------------------ */

const GONE = 'That was removed on another screen.';

/** `fn(ties)` gets the ties as they are saved now and returns them changed. */
function changeTies({ kind, rec, campaign }, fn) {
  const change = (r) => ({ ...r, ties: fn(Array.isArray(r.ties) ? r.ties : []) });
  if (kind === 'people') return changeRecord('npcs', rec, change);
  return changeCampaign(campaign, (c) => {
    if (!(c.factions || []).some((f) => f?.id === rec.id)) throw new Error(GONE);
    c.factions = c.factions.map((f) => (f?.id === rec.id ? change(f) : f));
  });
}

/** Add it, or write over the one of its id. `holder` is { kind, rec, campaign }. */
export const saveTie = (holder, tie) => changeTies(holder, (ties) => (ties.some((t) => t?.id === tie.id)
  ? ties.map((t) => (t?.id === tie.id ? { ...t, ...tie } : t)) : [...ties, tie]));
export const removeTie = (holder, id) => changeTies(holder, (ties) => ties.filter((t) => t?.id !== id));

/* ------------------------------------------------------------------ */
/* all of them                                                         */
/* ------------------------------------------------------------------ */

const isSeen = { people: (p) => p.shown === undefined || p.shown === true, factions: (f) => f.public === true || f.public === 1 };

/**
 * Everything there is to know: { nodes: Map key -> { key, kind, id, name, seen,
 * rec }, ties: [], of: Map key -> its ties }. A tie here runs from `a` to `b`,
 * both keys ("people/npc-vex"), says where it is `from`: 'tie', 'text',
 * 'standing' or 'play', and has `own` and `holder` when it can be changed.
 *
 * `places` are pages that name somebody, [{ id, name, people, rec }]. Whether
 * they are there is not known, and not said. The DM's picture in a talk has them, and the web of the whole campaign does not.
 *
 * With `players`, only what players may see. For them the server has decided
 * that already; this is for a device that has none.
 */
export function readWorld({ campaign, people = [], heroes = [], events = [], places = [], players = false }) {
  const nodes = new Map();
  const add = (kind, rec, seen) => {
    if (!rec?.id || rec._error || (players && !seen)) return;
    nodes.set(`${kind}/${rec.id}`, { key: `${kind}/${rec.id}`, kind, id: rec.id, name: say(rec.name).trim() || 'No name', seen, rec });
  };
  for (const p of castOf(people, campaign)) add('people', p, isSeen.people(p));
  for (const f of campaign?.factions || []) add('factions', f, isSeen.factions(f));
  for (const h of heroes) add('heroes', h, true);
  if (!players) for (const p of places) add('places', p, p.rec?.shown === true);
  nodes.set(PARTY, { key: PARTY, kind: 'party', id: 'party', name: 'The party', seen: true });

  const ties = [];
  const put = (t) => { if (t.a !== t.b && nodes.has(t.a) && nodes.has(t.b)) ties.push(t); };
  const byName = new Map();
  for (const n of nodes.values()) {
    if (n.kind === 'people') byName.set(n.name.toLowerCase(), n.key);
    if (n.kind !== 'people' && n.kind !== 'factions') continue;
    for (const t of tiesOf(n.rec)) {
      if (players && t.shown !== true) continue;
      const other = `${t.to.kind}/${t.to.id}`;
      const [a, b] = t.way === 'in' ? [other, n.key] : [n.key, other];
      put({ key: `${n.key}:${t.id}`, a, b, both: t.way === 'both', words: say(t.words).trim() || 'knows', feeling: clamp(t.feeling),
        shown: t.shown === true, from: 'tie', own: t, holder: n.key });
    }
    const person = n.kind === 'people';
    const standing = person ? Number(n.rec.disposition) || 0 : clampRepute(n.rec.standing);
    if (standing) {
      put({ key: `${n.key}:standing`, a: n.key, b: PARTY, 
        words: `stands at ${person ? `${standing > 0 ? '+' : ''}${standing}` : standingWords(standing)} with`,
        feeling: Math.sign(standing) * (Math.abs(standing) > 4 ? 2 : 1), shown: true, from: 'standing' });
    }
    if (players) continue;
    const named = new Set();
    for (const text of [n.rec.where, n.rec.want, n.rec.agenda, ...(Array.isArray(n.rec.notes) ? n.rec.notes : [])]) {
      for (const m of say(text).matchAll(LINK)) if (ENDS.includes(m[2])) named.add(`${m[2]}/${m[3]}`);
    }
    for (const b of named) put({ key: `${n.key}:text:${b}`, a: n.key, b, words: 'is written of with', feeling: 0, shown: false, from: 'text' });
  }
  if (!players) for (const p of places) for (const id of p.people) put({ key: `places/${p.id}:text:${id}`, a: `people/${id}`, b: `places/${p.id}`, words: 'is named on the page', feeling: 0, shown: false, from: 'text' });
  const played = new Map();
  for (const ev of players ? [] : events) {
    const b = byName.get(say(ev.payload?.name).toLowerCase());
    if (ev.type !== 'npc_relationship' || !b || !ev.characterId) continue;
    const key = `heroes/${ev.characterId}`;
    const id = `${key}:play:${b}`;
    played.set(id, { key: id, a: key, b, sum: (played.get(id)?.sum || 0) + (Number(ev.payload.delta) || 0) });
  }
  for (const { sum, ...t } of played.values()) {
    if (sum) put({ ...t, words: `has gone ${sum > 0 ? '+' : ''}${sum} in play with`, feeling: Math.sign(sum) * (Math.abs(sum) > 2 ? 2 : 1), shown: false, from: 'play' });
  }

  const of = new Map();
  for (const t of ties) for (const k of [t.a, t.b]) { if (!of.has(k)) of.set(k, []); of.get(k).push(t); }
  return { nodes, ties, of };
}

/** Has somebody written a tie? What is known already is not worth a web alone. */
export const hasTies = (world) => world.ties.some((t) => t.from === 'tie');

/* ------------------------------------------------------------------ */
/* the few in the picture                                              */
/* ------------------------------------------------------------------ */

/** Always the same number for the same words, spread evenly. */
function hash(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  h = Math.imul(h ^ (h >>> 15), 2246822507);
  h = Math.imul(h ^ (h >>> 13), 3266489909);
  return (h ^ (h >>> 16)) >>> 0;
}

export const otherEnd = (t, key) => (t.a === key ? t.b : t.a);
const weight = (t) => ({ tie: 10, play: 6, text: 3, standing: 1 }[t.from] + Math.abs(t.feeling));

/** Who has the most ties, for a web that nobody was picked for. */
export function mostKnown(world) {
  let best = null;
  for (const [key, ties] of world.of) {
    if (key === PARTY) continue;
    const n = ties.reduce((sum, t) => sum + (t.from === 'tie' ? 100 : 1), 0);
    if (!best || n > best.n || (n === best.n && key < best.key)) best = { key, n };
  }
  return best?.key || null;
}

/**
 * Who is one or two steps from `centre`: { steps: Map key -> { step, by }, ties,
 * left }. `most` is how many fit; `left` is how many there were no room for.
 * The party is a last stop: half the world stands somewhere with it.
 */
export function near(world, centre, { steps = 2, most = 24 } = {}) {
  const got = new Map([[centre, { step: 0, by: null }]]);
  const missed = new Set();
  let edge = [centre];
  for (let step = 1; step <= steps; step += 1) {
    const found = new Map();
    for (const from of edge) {
      if (step > 1 && from === PARTY) continue;
      for (const t of world.of.get(from) || []) {
        const key = otherEnd(t, from);
        if (got.has(key) || missed.has(key) || (step > 1 && key === PARTY)) continue;
        const had = found.get(key);
        const w = weight(t);
        if (!had || w > had.w || (w === had.w && hash(from) < hash(had.by))) found.set(key, { by: from, w });
      }
    }
    const ranked = [...found].sort((x, y) => y[1].w - x[1].w || hash(x[0]) - hash(y[0]) || (x[0] < y[0] ? -1 : 1));
    edge = [];
    for (const [key, { by }] of ranked) {
      // Whoever is known only by somebody there was no room for is left out too.
      edge.push(key);
      if (got.size > most) missed.add(key); else got.set(key, { step, by });
    }
  }
  const ties = [];
  for (const key of got.keys()) {
    for (const t of world.of.get(key) || []) {
      if (t.a !== key || !got.has(t.b)) continue;
      if ((t.a === PARTY || t.b === PARTY) && t.a !== centre && t.b !== centre) continue;
      ties.push(t);
    }
  }
  return { steps: got, ties, left: missed.size };
}

// Places are fixed: 8 round the middle, 16 round those, then 24. The first two
// rings are written out so that all 24 fit a phone at a size that can be read,
// no name of NAME_WIDE meets another, and none is behind one nearer in.
export const NAME_WIDE = 84;
const NEAREST = [null, [[100, 0], [75, 86], [0, 128]], [[160, 50], [182, 140], [132, 212], [44, 245]]];
const RINGS = [];
function ringOf(n) {
  if (!RINGS[n]) {
    const quarter = NEAREST[n] || Array.from({ length: 2 * n }, (_, i) => ((i + 0.5) * Math.PI) / (4 * n))
      .map((a) => [Math.cos(a) * 112 * n, Math.sin(a) * 123 * n]);
    const all = quarter.flatMap(([x, y]) => [[x, y], [-x, y], [x, -y], [-x, -y]].map(([p, q]) => `${p + 0},${q + 0}`));
    RINGS[n] = [...new Set(all)].map((xy) => { const [x, y] = xy.split(',').map(Number); return { x, y }; });
  }
  return RINGS[n];
}

/**
 * Where each stands: Map key -> { x, y }, the centre at 0, 0. Everybody has an
 * order of places they like, made from their id alone, and takes the first
 * that is free. So the same people stand in the same places, whatever order
 * they came in, and a new one pushes aside one or two and not everybody.
 * Somebody two steps away stands as near as can be to whom they are known by.
 */
export function place(steps) {
  const out = new Map();
  const taken = new Set();
  const byHash = [...steps].sort(([a], [b]) => hash(a) - hash(b) || (a < b ? -1 : 1));
  for (const step of [0, 1, 2]) {
    for (const [key, it] of byHash) {
      if (it.step !== step) continue;
      if (!step) { out.set(key, { x: 0, y: 0 }); continue; }
      const by = step === 2 ? out.get(it.by) : null;
      const toward = by && (by.x || by.y) ? Math.atan2(by.y, by.x) : null;
      // No room in their own ring: the one inside it, before one further out.
      for (const ring of step === 2 ? [2, 1, 3, 4, 5, 6, 7, 8, 9] : [1, 2, 3, 4, 5, 6, 7, 8, 9]) {
        let best = null;
        ringOf(ring).forEach((p, i) => {
          if (taken.has(p)) return;
          const off = toward === null ? 0 : Math.atan2(p.y, p.x) - toward;
          const like = Math.abs(Math.atan2(Math.sin(off), Math.cos(off))) + hash(`${key}/${i}`) / 2 ** 32 / (toward === null ? 1 : 8);
          if (!best || like < best.like) best = { p, like };
        });
        if (best) { taken.add(best.p); out.set(key, { ...best.p }); break; }
      }
    }
  }
  return out;
}
