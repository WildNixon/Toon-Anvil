/**
 * What a night comes to: whose story it is, a title for it, the few numbers
 * worth saying out loud, and the charts that have something in them.
 *
 * Pure, like chartdata.js, which does the counting. The big numbers are read
 * off the charts wherever a chart has them, so the two can never disagree.
 */

import { forCampaign, summarise } from '../../core/events.js';
import { buildMetric, inRange, nightsOf } from '../../core/chartdata.js';

/**
 * The events a story is told from. A hero's own story is every campaign they
 * have been in; everybody's is the campaign on the table.
 */
export function storyOf(events, { hero = null, campaign = null } = {}) {
  if (hero) {
    const been = new Set(events.filter((e) => e.characterId === hero).map((e) => e.campaignId || ''));
    if (been.size) return events.filter((e) => been.has(e.campaignId || ''));
  }
  return campaign ? forCampaign(events, campaign.id).events : events;
}

/** A rumour is the world's and nobody's own, and it is a loose end of every hero of its campaign. */
export const isHeard = (e, campaign) => e.type === 'rumour_heard' && (!campaign || !e.campaignId || e.campaignId === campaign.id);

/** Which ranges there is anything to choose between, newest first. */
export function rangesOf(story, now = Date.now()) {
  const nights = nightsOf(story);
  if (!nights.length) return ['all'];
  const on = inRange(story, 'tonight', now).length > 0;
  return [on && 'tonight', nights.length > (on ? 1 : 0) && 'last', nights.length > 2 && 'last3', 'all']
    .filter(Boolean);
}

/**
 * The nights to open on. Play nobody marked as a session belongs to no night,
 * so when that is the newest thing here, the newest night would hide it.
 */
export function firstRange(story, now = Date.now()) {
  const ranges = rangesOf(story, now);
  const night = nightsOf(story).at(-1);
  const latest = Date.parse(story.at(-1)?.ts);
  return night && latest > Date.parse(night.events.at(-1)?.ts) ? 'all' : ranges[0];
}

/* ------------------------------------------------------------------ */

const short = (s, n = 38) => { const t = String(s || '').trim(); return t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t; };

/** What a night is remembered as: the first of these that happened. */
export function titleOf(events, names = new Map()) {
  const all = (type) => events.filter((e) => e.type === type);
  const last = (type) => all(type).at(-1);
  const said = (type, key) => short(last(type)?.payload?.[key]);
  const fell = last('downed');
  const ended = all('encounter_end').map((e) => e.payload?.outcome);
  const tries = [
    () => said('quest_complete', 'quest') && `The end of “${said('quest_complete', 'quest')}”`,
    () => ended.includes('lost') && 'The night it all went wrong',
    () => fell && (names.get(fell.characterId) ? `The night ${short(names.get(fell.characterId))} fell` : 'The night a hero fell'),
    () => said('promise_broken', 'to') && `A promise to ${said('promise_broken', 'to')}, broken`,
    () => all('crit').length >= 4 && 'The night the dice were kind',
    () => all('fumble').length >= 4 && 'The night the dice turned',
    () => said('region_moved', 'regionName') && `The road to ${said('region_moved', 'regionName')}`,
    () => said('promise_made', 'to') && `A promise to ${said('promise_made', 'to')}`,
    () => last('secret_learned') && 'The night of the secret',
    () => said('npc_met', 'name') && `The night we met ${said('npc_met', 'name')}`,
    () => ended.includes('won') && 'A fight well won',
    () => all('kill').length > 0 && 'Steel and trouble',
    () => all('purchase').length > 2 && 'A day at the market',
    () => last('rest_long') && 'A quiet night by the fire',
  ];
  for (const t of tries) { const got = t(); if (got) return got; }
  return 'A quiet night';
}

/**
 * One row of numbers a table would cheer at. Nothing is said about a zero.
 * Four, unless a chart was held back: then its numbers are all here instead.
 */
export function numbersOf(built, events, held = [], most = 4) {
  const s = summarise(events);
  const total = (key, i) => (built[key]?.series?.[i]?.values || []).reduce((a, b) => a + b, 0);
  const dice = (built.d20?.counts || []).reduce((a, b) => a + b, 0);
  const crits = total('crits', 0);
  const ones = total('crits', 1);
  const all = [
    ['damage dealt', total('damage', 0), 'damage'],
    [s.kills === 1 ? 'foe beaten' : 'foes beaten', s.kills],
    [crits === 1 ? 'critical hit' : 'critical hits', crits, 'crits'],
    ['damage taken', total('damage', 1), 'damage'],
    ['hit points healed', total('damage', 2), 'damage'],
    [ones === 1 ? 'natural 1' : 'natural 1s', ones, 'crits'],
    [dice === 1 ? 'd20 rolled' : 'd20s rolled', dice, 'd20'],
    ['gp gained', Math.round(total('coin', 0)), 'coin'],
    ['gp spent', Math.round(s.copperSpent / 100), 'coin'],
    [s.spellsCast === 1 ? 'spell cast' : 'spells cast', s.spellsCast],
    [s.npcsMet === 1 ? 'person met' : 'people met', s.npcsMet],
  ].filter(([, n]) => n > 0);
  const must = all.filter(([, , chart]) => held.includes(chart));
  const rest = all.filter((x) => !must.includes(x)).slice(0, Math.max(0, most - must.length));
  return all.filter((x) => must.includes(x) || rest.includes(x)).map(([label, value]) => ({ label, value }));
}

/** The biggest blow, in a sentence, or ''. */
export function bestBlow(events, names = new Map()) {
  let best = null;
  for (const e of events) {
    if (e.type === 'damage_dealt' && Number(e.payload?.amount) > (Number(best?.payload?.amount) || 0)) best = e;
  }
  if (!best || Number(best.payload.amount) < 5) return '';
  const who = names.get(best.characterId);
  const on = short(best.payload.target);
  return `The biggest hit: ${best.payload.amount}${on ? ` on ${on}` : ''}${who ? `, by ${who}` : ''}.`;
}

const CHARTS = ['d20', 'damage', 'crits', 'coin', 'used'];

const holds = (b) => (b.counts || []).some((n) => n > 0) || (b.rows || []).length > 0
  || (b.series || []).some((q) => q.values.some((n) => n > 0));

/** What each chart waits for, and how that is said. */
const WAITS = { d20: 'eight d20s', damage: 'a second night or hero to compare', crits: 'a second night or hero to compare',
  coin: 'a second day of coin', used: 'three different spells or features' };

/** Enough to be worth a picture. One bar says less than its number does. */
function worth(id, b, part, hero) {
  if (id === 'd20') return b.counts.reduce((x, y) => x + y, 0) >= 8;
  if (id === 'coin') return b.groups.length >= 2;
  if (id === 'used') return b.rows.length >= 3;
  const heroes = b.groups.filter((g, i) => g.label !== 'No one named' && b.series.some((q) => q.values[i] > 0));
  const types = id === 'crits' ? ['crit', 'fumble'] : ['damage_dealt', 'damage_taken', 'healed'];
  return heroes.length >= 2 || nightsOf(part)
    .filter((n) => n.events.some((e) => types.includes(e.type) && (!hero || e.characterId === hero))).length >= 2;
}

/**
 * The charts of one stretch of the story: `full` are worth drawing, `held`
 * have something in them but not yet enough, and `wait` says what is missing.
 * `part` is already cut to the nights asked for, so the nights are worked out
 * once and not once a chart.
 */
export function chartsOf(part, { heroes, hero = null, campaign = null }) {
  const built = Object.fromEntries(CHARTS.map((id) => [id, buildMetric(id, part, {
    seat: 'player', heroes, who: hero ? [hero] : 'all', campaign, everything: Boolean(hero) || !campaign,
  })]));
  const some = CHARTS.filter((id) => holds(built[id]));
  const full = some.filter((id) => worth(id, built[id], part, hero));
  const held = some.filter((id) => !full.includes(id));
  const words = [...new Set(held.map((id) => WAITS[id]))];
  const wait = !words.length ? '' : `${full.length ? 'More charts' : 'Charts'} join in with ${
    words.length > 1 ? `${words.slice(0, -1).join(', ')} or ${words.at(-1)}` : words[0]}.`;
  return { built, full, held, wait };
}
