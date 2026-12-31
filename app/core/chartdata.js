/**
 * What the charts say, worked out from the record. No DOM, no fetching: the
 * same events and the same context always give the same chart.
 *
 * Two rules. A number here is the number the Story and the Chronicle show
 * for the same events, so the counting they already do (events.js) is used
 * and not repeated. And nothing is drawn that the record cannot support:
 * what is counted, and what is left out, is said in the chart's note.
 */

import { forCampaign, isPlay, numberSessions, summarise } from './events.js';
import { standingStep } from './regard.js';
import { clampRepute } from '../modes/shop/pricing.js';

/* ------------------------------------------------------------------ */
/* nights                                                              */
/* ------------------------------------------------------------------ */

// Quiet for this long and it is another night. The server says the same
// (SESSION_GAP in tools/table.py).
const QUIET = 6 * 3600 * 1000;
const at = (ev) => Date.parse(ev?.ts);

/**
 * The nights played, first to last, numbered as numberSessions() numbers
 * them: [{ n, events }]. A start marked before sessions had an id opens a
 * night that lasts until the next one or a long silence. What belongs to no
 * night (a DM preparing, or older still) is in none of them.
 */
export function nightsOf(events) {
  const { of } = numberSessions(events);
  const nights = new Map();
  const open = (n) => { if (!nights.has(n)) nights.set(n, { n, events: [] }); return nights.get(n); };
  const counted = new Set();
  let count = 0;
  let marked = null;
  let before = NaN;
  for (const ev of events) {
    if (ev.sessionId) {
      marked = null;
      const n = of.get(ev.sessionId);
      if (n) open(n).events.push(ev);
      // numberSessions() counts a session at its first piece of play.
      if (n && !counted.has(n) && isPlay(ev)) { counted.add(n); count += 1; }
    } else {
      if (ev.type === 'session_start') marked = open(count += 1);
      else if (at(ev) - before > QUIET) marked = null;
      marked?.events.push(ev);
    }
    before = at(ev);
  }
  return [...nights.values()].sort((a, b) => a.n - b.n);
}

/** Which nights: tonight, the last one, the last three, one by number, all. */
export const RANGES = { tonight: 'Tonight', last: 'Last night', last3: 'The last three nights', all: 'All of it' };
const ONE_NIGHT = /^night:[1-9]\d{0,3}$/;
export const isRange = (r) => Object.hasOwn(RANGES, r) || ONE_NIGHT.test(r);
export const rangeLabel = (r) => RANGES[r] || (ONE_NIGHT.test(r) ? `Night ${r.slice(6)}` : RANGES.all);

export function inRange(events, range, now) {
  if (range === 'all' || !isRange(range)) return events;
  const nights = nightsOf(events);
  const latest = nights.at(-1);
  // Tonight is only tonight while the table is still talking.
  const on = latest && now - at(latest.events.at(-1)) <= QUIET;
  const take = {
    tonight: on ? [latest] : [],
    last: on ? nights.slice(-2, -1) : nights.slice(-1),
    last3: nights.slice(-3),
  }[range] || nights.filter((x) => x.n === Number(range.slice(6)));
  return take.flatMap((x) => x.events);
}

/* ------------------------------------------------------------------ */
/* counting                                                            */
/* ------------------------------------------------------------------ */

const plural = (n, one, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;
const sum = (list) => list.reduce((a, b) => a + b, 0);
const tidy = (n) => +n.toFixed(2);

/**
 * Blows, each written once. Where the DM's Stage kept a fight's score, what
 * the players' own screens wrote of the same blows is put aside, exactly as
 * summarise() does it, so the heroes add up to the total on the Story.
 */
function blows(events, type, whose) {
  const of = (e) => `${e.fightId}|${whose(e)}`;
  const mine = events.filter((e) => e.type === type);
  const scored = new Set(mine.filter((e) => e.fightId && e.payload?.via === 'stage').map(of));
  return mine.filter((e) => !e.fightId || e.payload?.via === 'stage' || !scored.has(of(e)));
}

/** The heroes asked about, and a way to put an event under one of them. */
function cast({ heroes = [], who = 'all' }) {
  const all = !Array.isArray(who);
  const seated = heroes.filter((h) => all || who.includes(h.id));
  const known = new Set(heroes.map((h) => h.id));
  return {
    all, seated,
    wants: (ev) => all || who.includes(ev.characterId),
    /** Values per hero, then for heroes gone from the shelf, then for nobody. */
    split(valueOf, events) {
      const tally = new Map();
      for (const ev of events) {
        const id = known.has(ev.characterId) ? ev.characterId : ev.characterId ? '?' : '';
        if (all || who.includes(ev.characterId)) tally.set(id, (tally.get(id) || 0) + valueOf(ev));
      }
      return tally;
    },
  };
}

const OTHERS = [['?', 'Heroes no longer here'], ['', 'No one named']];

/**
 * Grouped by hero: one series per tally. With the whole party asked for, a
 * hero with nothing in any of them is named in `quiet` instead of drawn as a
 * row of zeros. A hero who was picked by name is always drawn.
 */
function byHero(people, series) {
  const some = (h) => series.some((q) => q.tally.get(h.id));
  const drawn = people.all && people.seated.some(some) ? people.seated.filter(some) : people.seated;
  const still = people.seated.filter((h) => !drawn.includes(h)).map((h) => h.name || 'Unnamed');
  const extra = OTHERS.filter(([id]) => series.some((q) => q.tally.get(id)));
  const ids = [...drawn.map((h) => h.id), ...extra.map(([id]) => id)];
  return {
    groups: [...drawn.map((h) => ({ label: h.name || 'Unnamed' })),
      ...extra.map(([, label]) => ({ label }))],
    drawn: drawn.length,
    quiet: still.length ? ` Nothing yet for ${still.join(', ')}.` : '',
    series: series.map(({ tally, ...q }) => ({ ...q, values: ids.map((id) => tally.get(id) || 0) })),
    rowHead: 'Hero',
  };
}

/** The nights these events are from, under the numbers the campaign gave them. */
function nightsIn(events, whole) {
  const asked = new Set(events);
  return nightsOf(whole).filter((n) => n.events.some((e) => asked.has(e)));
}

const face = (n) => (Number.isInteger(Number(n)) && n >= 1 && n <= 20 ? Number(n) : null);

/**
 * An attack from the sheet is on the record twice: the attack, and the roll
 * that the dice rail shows. These are the attacks whose roll is there too.
 */
function rolledAttacks(events) {
  const twice = new Set();
  const waiting = new Map();
  for (const ev of events) {
    if (ev.type === 'attack') waiting.set(ev.characterId, ev);
    if (ev.type !== 'roll' || ev.payload?.kind !== 'attack') continue;
    const was = waiting.get(ev.characterId);
    if (was && was.payload?.nat === ev.payload.nat && was.payload?.total === ev.payload.total) {
      twice.add(was);
      waiting.delete(ev.characterId);
    }
  }
  return twice;
}

/** Every d20 that hit the table, as faces, for one event. */
function facesOf(ev, twice) {
  const p = ev.payload || {};
  if (ev.type === 'roll') return (Array.isArray(p.faces) ? p.faces : [p.nat]).map(face).filter(Boolean);
  // The solo tracker writes the attack alone. With advantage only the better
  // die is there, and a better die is not an even one, so it is left out.
  if (ev.type === 'attack' && !twice.has(ev) && !p.advantage && !p.disadvantage) return [face(p.nat)].filter(Boolean);
  // Likewise its death saves, which it signs with a name.
  if (ev.type === 'death_save' && p.name) return [face(p.roll)].filter(Boolean);
  return [];
}

const top = (rows) => rows.reduce((a, b) => (b.value > (a?.value || 0) ? b : a), null);
const isPlayer = (ctx) => ctx.seat === 'player';
const seen = (ctx, list) => (list || []).filter((x) => x && (!isPlayer(ctx) || x.public)
  && (!Array.isArray(ctx.who) || ctx.who.includes(x.id)));

/* ------------------------------------------------------------------ */
/* the questions                                                       */
/* ------------------------------------------------------------------ */

/**
 * Each: question (the title, unless the DM writes one), forms (the first is
 * the usual one), needs (what ctx or the log has to hold), subject (what
 * `who` picks from), timed (whether `range` means anything), playerSafe, and
 * build(events, ctx), which returns the argument for the chart.
 *
 * `playerSafe: false` never reaches a player. tools/table.py holds the same
 * list, and tests/test_board.py fails when the two differ.
 */
export const METRICS = {
  d20: {
    question: 'How have the d20s landed?',
    forms: ['histogram'], needs: ['events'], subject: 'heroes', timed: true, playerSafe: true,
    build(events, ctx) {
      const people = cast(ctx);
      const twice = rolledAttacks(events);
      const counts = Array(20).fill(0);
      for (const ev of events) if (people.wants(ev)) for (const f of facesOf(ev, twice)) counts[f - 1] += 1;
      const total = sum(counts);
      const mean = total ? sum(counts.map((n, i) => n * (i + 1))) / total : 0;
      return { counts, expected: total / 20,
        answer: total ? `${plural(total, 'die', 'dice')}, ${mean.toFixed(1)} on average. An even die gives 10.5.` : '',
        note: 'Every d20 on the record. With advantage or disadvantage, both dice count.',
        empty: 'No d20s on the record yet. Roll one from a hero\'s page and it lands here.' };
    },
  },
  damage: {
    question: 'Who dealt it, and who took it?',
    forms: ['columns'], needs: ['events', 'heroes'], subject: 'heroes', timed: true, playerSafe: true,
    build(events, ctx) {
      const people = cast(ctx);
      const amount = (e) => Number(e.payload?.amount) || 0;
      const dealt = people.split(amount, blows(events, 'damage_dealt', () => ''));
      const taken = people.split(amount, blows(events, 'damage_taken', (e) => e.characterId || ''));
      const healed = people.split(amount, events.filter((e) => e.type === 'healed' && e.characterId));
      const out = byHero(people, [{ label: 'Dealt', tally: dealt }, { label: 'Taken', tally: taken },
        { label: 'Healed', tally: healed }]);
      const best = top(out.groups.map((g, i) => ({ label: g.label, value: out.series[0].values[i] }))
        .slice(0, out.drawn));
      const nobody = out.groups.at(-1)?.label === 'No one named';
      if (nobody) out.groups.at(-1).note = 'No hero was named when these hits went in.';
      return { ...out,
        answer: best ? `${best.label} dealt the most with a name on it: ${best.value.toLocaleString()}.` : '',
        note: `Damage as it landed, after resistance. Healed is healing received, as it was entered.${
          nobody ? ' No one named: hits that went in without a hero\'s name.' : ''}${out.quiet}`,
        empty: 'No blows on the record yet. The first hit starts this chart.' };
    },
  },
  crits: {
    question: 'Who has the luck in a fight?',
    forms: ['columns'], needs: ['events', 'heroes'], subject: 'heroes', timed: true, playerSafe: true,
    build(events, ctx) {
      const people = cast(ctx);
      const count = (type) => people.split(() => 1, events.filter((e) => e.type === type));
      const out = byHero(people, [{ label: 'Critical hits', colour: '--chart-4', tally: count('crit') },
        { label: 'Natural 1s', colour: '--chart-2', tally: count('fumble') }]);
      return { ...out,
      note: `On attack rolls. Checks and saves are in the d20 chart.${out.quiet}`,
      empty: 'No critical hits and no natural 1s yet. The dice are waiting.' };
    },
  },
  coin: {
    question: 'Where did the coin go?',
    forms: ['columns'], needs: ['events'], subject: 'heroes', timed: true, playerSafe: true,
    build(events, ctx) {
      const people = cast(ctx);
      const days = new Map();
      for (const ev of events) {
        const p = ev.payload || {};
        const cp = { sale: Number(p.priceCp), purchase: -Number(p.priceCp), gold_change: Number(p.delta), traded: Number(p.delta) }[ev.type];
        if (!cp || !people.wants(ev)) continue;
        const day = p.day === undefined || p.day === null ? NaN : Number(p.day);
        const key = Number.isFinite(day) ? day : 'none';
        if (!days.has(key)) days.set(key, { in: 0, out: 0 });
        days.get(key)[cp > 0 ? 'in' : 'out'] += Math.abs(cp);
      }
      const order = [...days.keys()].sort((a, b) => (a === 'none' ? -1 : b === 'none' ? 1 : a - b));
      const gp = (side) => order.map((d) => tidy(days.get(d)[side] / 100));
      const [came, went] = [sum(order.map((d) => days.get(d).in)), sum(order.map((d) => days.get(d).out))];
      return { ordered: true, unit: 'gp', rowHead: 'Day',
        groups: order.map((d) => ({ label: d === 'none' ? 'No day' : `Day ${d}` })),
        series: [{ label: 'Came in', values: gp('in'), colour: '--chart-3' },
          { label: 'Went out', values: gp('out'), colour: '--chart-4' }],
        answer: order.length ? `${tidy(came / 100).toLocaleString()} gp in, ${tidy(went / 100).toLocaleString()} gp out.` : '',
        note: `By the campaign's own days. In: sales, loot, and coin added to a purse. Out: purchases, and coin taken from one.${
          days.has('none') ? ' "No day" was logged outside a campaign.' : ''}`,
        empty: 'No coin has changed hands yet. The Market will see to that.' };
    },
  },
  party: {
    question: 'How is everyone holding up?',
    forms: ['flasks', 'bars'], needs: ['heroes'], subject: 'heroes', timed: false, playerSafe: true, edits: 'hp',
    build(_events, ctx) {
      const list = cast(ctx).seated.filter((h) => Number(h.hp?.max) > 0).map((h) => ({ id: h.id, label: h.name || 'Unnamed',
        colour: h.colour, value: Number(h.hp.current) || 0, max: Number(h.hp.max), temp: Number(h.hp.temp) || 0 }));
      const low = list.filter((r) => r.value * 2 <= r.max);
      const answer = !list.length ? '' : !low.length ? 'Nobody is below half.'
        : `At half or below: ${low.map((r) => r.label).join(', ')}.`;
      return ctx.form === 'bars'
        ? { answer, rowHead: 'Hero', valueHead: 'Hit points',
          rows: list.map((r) => ({ ...r, note: r.temp ? `+${r.temp} temporary` : '' })),
          empty: 'No heroes here yet.' }
        : { answer, items: list, empty: 'No heroes here yet. Each one brings a flask.' };
    },
  },
  standings: {
    question: 'How do the factions feel about the party?',
    forms: ['lines', 'diverging'], needs: ['events', 'campaign'], subject: 'factions', timed: true, playerSafe: true,
    edits: 'standing',
    build(events, ctx) {
      const list = seen(ctx, ctx.campaign?.factions);
      const now = (f) => clampRepute(f.standing);
      const empty = 'No factions to show yet.';
      if (ctx.form === 'diverging') {
        return { min: -10, max: 10, ends: ['Hostile', 'Revered'], rowHead: 'Faction', valueHead: 'Standing', noteHead: 'In a word',
          rows: list.map((f) => ({ id: f.id, label: f.name, value: now(f), colour: f.colour,
            note: standingStep(f.standing) })), empty };
      }
      const today = Number(ctx.campaign?.day) || 1;
      const readings = events.filter((e) => e.type === 'faction_standing'
        && Number.isFinite(Number(e.payload?.day ?? NaN)) && Number.isFinite(Number(e.payload?.value ?? NaN)));
      return { xLabel: 'Day', yMin: -10, yMax: 10, refY: 0, refLabel: 'Neither friend nor foe', step: true, signed: true,
        series: list.map((f) => {
          // The last word on each day, and today's as the campaign has it.
          const days = new Map(readings.filter((e) => (e.payload.factionId ? e.payload.factionId === f.id
            : e.payload.name === f.name)).map((e) => [Number(e.payload.day), Number(e.payload.value)]));
          days.set(today, now(f));
          return { label: f.name, colour: f.colour, points: [...days].map(([x, y]) => ({ x, y })) };
        }),
        note: 'From -10, hostile, to 10, revered. Each line starts where its first change was written down.', empty };
    },
  },
  clocks: {
    question: 'What is running out?',
    forms: ['dials', 'bars'], needs: ['campaign'], subject: 'clocks', timed: false, playerSafe: true, edits: 'clock',
    build(_events, ctx) {
      const list = seen(ctx, ctx.campaign?.clocks).map((c) => ({ id: c.id, label: c.label,
        filled: Number(c.filled) || 0, size: Number(c.size) || 6,
        note: isPlayer(ctx) || c.public ? '' : 'Hidden from players' }));
      const near = list.filter((c) => c.filled < c.size && c.size - c.filled <= 1);
      const answer = near.length ? `One step from striking: ${near.map((c) => c.label).join(', ')}.` : '';
      const empty = 'No clocks are running. Enjoy the quiet.';
      return ctx.form === 'bars' ? { answer, empty, rowHead: 'Clock', valueHead: 'Filled',
        rows: list.map((c) => ({ id: c.id, label: c.label, value: c.filled, max: c.size, note: c.note })) }
        : { answer, empty, items: list };
    },
  },
  prices: {
    question: 'Where is it dear to shop?',
    forms: ['bars'], needs: ['campaign'], subject: 'regions', timed: false, playerSafe: true, edits: 'price',
    build(_events, ctx) {
      const list = (ctx.campaign?.regions || []).filter((r) => r && (!Array.isArray(ctx.who) || ctx.who.includes(r.id)));
      return { unit: 'x', ref: { value: 1, label: 'Usual price' }, rowHead: 'Region', valueHead: 'Prices',
        rows: list.map((r) => ({ id: r.id, label: r.name, value: Number(r.priceMod) || 1,
          note: r.id === ctx.campaign.currentRegionId ? 'The party is here' : '' })),
        empty: 'No regions yet. Each one sets its own prices.' };
    },
  },
  spotlight: {
    question: 'Who has had the attention?',
    forms: ['bars'], needs: ['events', 'heroes'], subject: 'heroes', timed: true, playerSafe: false,
    build(events, ctx) {
      const people = cast(ctx);
      const twice = rolledAttacks(events);
      // One thing done, one moment: a crit is part of its attack, and the
      // roll written beside a save or an initiative is the same roll.
      const told = new Set(['crit', 'fumble', 'initiative', 'death_save']);
      const moments = events.filter((e) => e.characterId && e.cat !== 'world' && e.cat !== 'session'
        && !(told.has(e.type) && !(e.type === 'death_save' && e.payload?.name)) && !twice.has(e)
        // A casting is on the record itself, however many dice it rolled.
        && !(e.type === 'roll' && e.payload?.kind === 'spell'));
      const tally = people.split(() => 1, moments);
      const rows = people.seated.map((h) => ({ id: h.id, label: h.name || 'Unnamed', colour: h.colour, value: tally.get(h.id) || 0 }));
      const least = rows.length > 1 && tally.size ? rows.reduce((a, b) => (b.value < a.value ? b : a)) : null;
      return { rows: tally.size ? rows : [], rowHead: 'Hero', valueHead: 'Moments',
        answer: least ? `The least so far: ${least.label}, with ${plural(least.value, 'moment')}.` : '',
        note: 'Moments on the record with a hero\'s name: rolls, blows, spells, purchases, promises. It cannot hear who talked.',
        empty: 'Nothing with a hero\'s name on it yet.' };
    },
  },
  nights: {
    question: 'What did each night bring?',
    forms: ['columns'], needs: ['events'], subject: null, timed: true, playerSafe: true,
    build(events, ctx) {
      const nights = nightsIn(events, ctx.whole);
      const each = nights.map((n) => summarise(n.events));
      return { ordered: true, rowHead: 'Night', groups: nights.map((n) => ({ label: `Night ${n.n}` })),
        series: [{ label: 'Fights', values: each.map((x) => x.fights) },
          { label: 'Foes beaten', values: each.map((x) => x.kills) }],
        note: 'Fights that were ended, and foes brought to nothing.',
        empty: 'No fights on the record yet. Peace, for now.' };
    },
  },
  night_length: {
    question: 'How long did we play?',
    forms: ['columns'], needs: ['events'], subject: null, timed: true, playerSafe: true,
    build(events, ctx) {
      const nights = nightsIn(events, ctx.whole);
      const hours = nights.map(({ events: list }) => {
        const times = list.map(at).filter(Number.isFinite);
        return times.length ? +((Math.max(...times) - Math.min(...times)) / 3600000).toFixed(1) : 0;
      });
      return { ordered: true, unit: 'h', rowHead: 'Night', groups: nights.map((n) => ({ label: `Night ${n.n}` })),
        series: [{ label: 'Hours', values: hours }],
        answer: hours.length ? `${tidy(sum(hours)).toLocaleString()} hours over ${plural(hours.length, 'night')}.` : '',
        note: 'From the first thing written down that night to the last.',
        empty: 'No nights on the record yet.' };
    },
  },
  used: {
    question: 'What did the heroes reach for?',
    forms: ['bars'], needs: ['events'], subject: 'heroes', timed: true, playerSafe: true,
    build(events, ctx) {
      const people = cast(ctx);
      const rows = new Map();
      for (const ev of events) {
        const p = ev.payload || {};
        const spell = ev.type === 'spell_cast';
        if (p.feature && spell) continue;
        if ((!spell && ev.type !== 'resource_spent') || !people.wants(ev)) continue;
        const label = String((spell ? p.spell || 'A slot, spell not named' : p.resource) || 'Not named');
        const id = `${ev.type}:${label}`;
        const row = rows.get(id) || { id, label, value: 0, points: 0, colour: spell ? '--chart-1' : '--chart-5' };
        row.value += 1;
        if (!spell) row.points += Number(p.amount) || 0;
        rows.set(id, row);
      }
      const list = [...rows.values()].sort((a, b) => b.value - a.value || a.label.localeCompare(b.label))
        .map(({ points, ...r }) => ({ ...r, note: points > r.value ? `${points.toLocaleString()} points` : '' }));
      const rest = list.slice(9);
      const kept = rest.length > 1 ? [...list.slice(0, 9), { id: 'rest', label: `${rest.length} others`,
        value: sum(rest.map((r) => r.value)), colour: '--muted' }] : list;
      return { rows: kept, rowHead: 'Used', valueHead: 'Times',
        legend: [{ label: 'Spells', colour: '--chart-1' }, { label: 'Features', colour: '--chart-5' }],
        note: 'How many times each was used.',
        empty: 'No spells cast and nothing spent yet.' };
    },
  },
  foes: {
    question: 'Which foes are still standing?',
    forms: ['bars'], needs: ['encounter'], subject: null, timed: false, playerSafe: false, edits: 'hp',
    build(_events, ctx) {
      return { rowHead: 'Foe', valueHead: 'Hit points',
        rows: (ctx.encounter?.combatants || []).filter((c) => c?.side === 'enemy' && Number(c.hpMax) > 0)
          .map((c) => ({ id: c.id, label: c.name, value: Number(c.hp) || 0, max: Number(c.hpMax) })),
        empty: 'No foes in Combat.' };
    },
  },
};

const known = (id) => (Object.hasOwn(METRICS, id) ? METRICS[id] : null);

/**
 * The argument object for a chart: `draw(buildMetric(...))` in ui/charts, or
 * hand it to the function named by its `form`.
 *
 * @param {object[]} events  the log as this seat reads it (wholeLog())
 * @param {object} ctx  { campaign, heroes: [{ id, name, colour?, hp: { current,
 *   max, temp } }], encounter, seat: 'player' | 'dm', now, everything } and,
 *   from the board entry, { id, title, form, who, range }. With a campaign,
 *   only its own part of the log counts, as on the Story; `everything` lifts
 *   that.
 */
export function buildMetric(id, events, ctx = {}) {
  const metric = known(id);
  if (!metric) throw new Error(`no such chart: ${id}`);
  const form = metric.forms.includes(ctx.form) ? ctx.form : metric.forms[0];
  const range = metric.timed && isRange(ctx.range) ? ctx.range : 'all';
  const own = ctx.campaign && !ctx.everything ? forCampaign(events || [], ctx.campaign.id)
    : { events: events || [], untracked: 0 };
  const part = inRange(own.events, range, Number(ctx.now ?? Date.now()));
  const { note, ...built } = metric.build(part, { ...ctx, form, whole: own.events });
  // The Story says this of its totals, and these are the same events.
  const old = metric.needs.includes('events') && range === 'all' && own.untracked
    ? 'Some of it is from before campaigns were tracked, and may belong to another.' : '';
  return { ...built, form, title: ctx.title || metric.question, ...(ctx.id ? { id: ctx.id } : {}),
    note: [range === 'all' ? '' : `${rangeLabel(range)}.`, note, old].filter(Boolean).join(' ') };
}

/* ------------------------------------------------------------------ */
/* the board                                                           */
/* ------------------------------------------------------------------ */

const MOST = 24;
const ID = /^[\w:-]{1,64}$/;

/** One entry with nothing in it but what a board may hold, or null. */
function cleanEntry(raw) {
  const metric = raw && known(raw.metric);
  if (!metric || typeof raw.id !== 'string' || !ID.test(raw.id)) return null;
  const who = Array.isArray(raw.who) && metric.subject
    ? [...new Set(raw.who.filter((x) => typeof x === 'string' && ID.test(x)))].slice(0, 40) : [];
  return {
    id: raw.id,
    metric: raw.metric,
    title: typeof raw.title === 'string' ? raw.title.trim().slice(0, 80) : '',
    form: metric.forms.includes(raw.form) ? raw.form : metric.forms[0],
    who: who.length ? who : 'all',
    range: metric.timed && isRange(raw.range) ? raw.range : 'all',
    shown: raw.shown === true && metric.playerSafe,
  };
}

/** Drops what is not a known entry, and a second entry with the same id. */
export function cleanBoard(list) {
  const out = new Map();
  for (const raw of Array.isArray(list) ? list : []) {
    const e = cleanEntry(raw);
    if (e && !out.has(e.id)) out.set(e.id, e);
  }
  return [...out.values()].slice(0, MOST);
}

/** What a DM who has never touched the board finds there. None of it is shown. */
export const DEFAULT_BOARD = Object.freeze([
  ['spotlight', 'tonight'], ['damage', 'tonight'], ['d20', 'all'], ['standings', 'all'], ['nights', 'all'],
].map(([metric, range]) => Object.freeze({ id: `first-${metric}`, metric, title: '',
  form: METRICS[metric].forms[0], who: 'all', range, shown: false })));

/**
 * The board of any campaign, old or new. An empty list is a board somebody
 * cleared, and stays empty; only a missing one gets the defaults. A player
 * has no defaults: they see what they were sent.
 */
export function boardOf(campaign, { seat = 'dm' } = {}) {
  if (seat === 'player') return cleanBoard(campaign?.board).filter((e) => e.shown);
  return cleanBoard(campaign?.board ?? DEFAULT_BOARD);
}

/** A new entry for the board, not shown until the DM says so. */
export function newEntry(metric, patch = {}) {
  const id = `b-${metric}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
  return cleanEntry({ range: 'all', ...patch, id, metric, shown: false });
}
