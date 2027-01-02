/**
 * The first two tabs of the DM's one screen: Main, for how it stands, and
 * Combat. The fight is the Stage's own (runner.js): it is one fight, on both.
 */

import { el, getState, repaint, selfPainting, sources, toast } from '../../core/store.js';
import { compendium } from '../../core/db.js';
import { ABILITIES, ABILITY_NAMES, SKILLS } from '../../core/rules2024.js';
import { PACE, TABS, askWords, duels, forecast, forecastWords, hardness, keepLine, linesOf, needWords, setCounts, oddsOf, oddsWords, opensOn, usualDc } from '../../core/screen.js';
import { buildMetric } from '../../core/chartdata.js';
import { draw as drawChart, lines } from '../../ui/charts/index.js';
import { statTile } from '../../ui/kit.js';
import { heroesFor } from '../../core/reveal.js';
import { addCharacter, addMonsters, bringToFight, runnerPanel, startFight, state as fight, turn } from './runner.js';
import * as desk from './fightdesk.js';
import { deskHere, dress } from './fight-bar.js';
import { slotsLeft } from './fighter.js';
import { boardPanel, ritualNotes } from './stage.js';
import { stagePrep, hasPrep } from './tonight.js';
import { chartHeroes, openAt, openMonster } from './shared.js';
import { stateSays, valueSays } from '../../core/tablerules.js';
import { deckDay } from './days.js';
import { thingsBox } from './screen-things.js';
import { fillWith } from './screen-campaign.js';
import { bringInBoard, waitingLine } from './bring-in.js';
import { getReadyBoard } from './get-ready.js';
import { putAwayBoard, windDownBoard } from './wind-down.js';
import { fitFight, fitWords } from '../../core/fit.js';
import { tableFoes } from '../../core/adventure.js';
import { roll } from '../../core/dice.js';
import { thingsOf } from '../../core/scene-things.js';
import { toWorld } from './heights.js';
import { fits, isLarge, listed, tuck, work } from './desk-fit.js';
import { isRead } from './desk-read.js';
import { nameOf } from './pointing.js';
import { box, btn, fine, fold, gapList, keptLines, ownLine, chance, percent, pick } from './screen-parts.js';
import { bookProse } from './crossrefs.js';

/* ------------------------------------------------------------------ */
/* the fight in numbers                                                */
/* ------------------------------------------------------------------ */

/** Both sides as they stand: those of the fight, or the party and the foes the scene has. */
export function sidesOf(S) {
  const on = fight.combatants.length > 0;
  if (on) {
    const as = (c) => ({ id: c.id, name: c.name, hp: Number(c.hp) || 0, max: Number(c.hpMax) || 1, ac: c.ac,
      d: c.kind === 'pc' ? S.heroes.find((d) => d.id === c.characterId) || null : null, stat: desk.statOf(c, S.ctx.monsters) });
    return { on, us: fight.combatants.filter((c) => c.side === 'ally').map(as), them: fight.combatants.filter((c) => c.side !== 'ally').map(as) };
  }
  return { on, us: S.heroes.map((d) => ({ id: d.id, name: d.name, d, hp: d.hp.current, max: d.hp.max || 1, ac: d.ac })),
    them: foesHere(S).filter((f) => !f.named).flatMap((f) => Array.from({ length: f.count }, (_, i) => ({ id: `${f.id}-${i}`, name: f.count > 1 ? `${f.m.name} ${i + 1}` : f.m.name,
      stat: f.m, hp: f.m.hp, max: f.m.hp || 1, ac: f.m.ac }))) };
}
const foesHere = (S) => S.found.foes.map((f) => ({ ...f, m: desk.monsterOf(f.id, S.ctx.monsters) })).filter((f) => f.m);

// What each round came to, so that the line has a past. Kept for this tab of the browser.
const KEY = 'toonanvil.screen.rounds';
let past = null;
function pastOf(id, round, us, them) {
  if (!past) { try { past = JSON.parse(sessionStorage.getItem(KEY)); } catch { /* none yet */ } }
  if (past?.id !== id) past = { id, rounds: {} };
  // Going back a turn takes back what came after.
  past.rounds = { ...Object.fromEntries(Object.entries(past.rounds).filter(([r]) => Number(r) < round)), [round]: [us, them] };
  try { sessionStorage.setItem(KEY, JSON.stringify(past)); } catch { /* the line is shorter, and that is all */ }
  return Object.entries(past.rounds).map(([r, v]) => ({ round: Number(r), us: v[0], them: v[1] }));
}

export function fightLine(S) {
  const { on, us, them } = sidesOf(S);
  if (!us.length || !them.length) return box('How the fight goes', fine(on ? 'It takes both sides to say how it goes.' : 'No foes in this scene, and no fight running. With one, this shows where it is heading.'));
  const now = fight.started ? fight.round : 0;
  const f = forecast(us, them, now, getState().tableRules);
  const been = fight.started ? pastOf(fight.fightId || 'here', now, f.points[0].us, f.points[0].them).filter((p) => p.round < now) : [];
  const all = [...been, ...f.points];
  const points = (side) => all.map((p) => ({ x: p.round, y: Math.round(p[side] * 100), note: p.round > now ? 'If it goes on like this' : '' }));
  const blank = them.filter((x) => !x.stat).length;
  return box(on ? 'How the fight goes' : 'How this fight would go', lines({ id: 'scr-fight', title: 'Hit points left on each side', xLabel: 'Round', unit: '%', yMin: 0, yMax: 100, guessFrom: now,
    series: [{ label: 'Party', colour: '--chart-1', points: points('us') }, { label: 'Foes', colour: '--chart-2', points: points('them') }],
    answer: forecastWords(f), note: `A dashed line is worked out: everybody does what they are best at, and no dice are thrown.${
      blank ? ` ${blank === 1 ? 'One of the foes has' : `${blank} of the foes have`} no stat block, and is counted as hitting nobody.` : ''}` }));
}

let against = null;       // the foe the table is about
function hitTable(S) {
  const { us, them } = sidesOf(S);
  const heroes = us.filter((h) => h.d);
  const kinds = [...new Map(them.filter((f) => f.stat && f.hp > 0).map((f) => [f.stat.name || f.name, f])).values()];
  if (!heroes.length || !kinds.length) return null;
  const foe = kinds.find((f) => (f.stat.name || f.name) === against) || kinds[0];
  const one = (n) => (Math.round(n * 10) / 10).toString();
  return box('Who hits whom', kinds.length > 1 ? pick('against', 'Against', kinds.map((f) => [f.stat.name || f.name, f.stat.name || f.name]), foe.stat.name || foe.name, (v) => { against = v; S.redraw(); }) : fine(`Against ${foe.stat.name || foe.name}, AC ${foe.ac}`),
    el('div', { class: 'scr-table' }, el('table', {}, el('thead', {}, el('tr', {}, ['Hero', 'Hits', 'Deals a turn', 'Is hit', 'Takes a turn'].map((t) => el('th', { scope: 'col' }, t)))),
      el('tbody', {}, duels(heroes, foe, getState().tableRules).map((r) => el('tr', {}, el('th', { scope: 'row' }, nameOf('hero', S.heroes.find((d) => d.name === r.name)?.id, r.name), r.with ? el('small', {}, r.with) : null),
        el('td', { class: 'num' }, percent(r.us)), el('td', { class: 'num' }, one(r.dealt)), el('td', { class: 'num' }, percent(r.them), r.act ? el('small', {}, r.act) : null), el('td', { class: 'num' }, one(r.taken))))))),
    fine('The misses are counted in what is dealt.'));
}

/* ------------------------------------------------------------------ */
/* the odds of any check                                               */
/* ------------------------------------------------------------------ */

const DCS = [[5, 'Very easy'], [10, 'Easy'], [15, 'Medium'], [20, 'Hard'], [25, 'Very hard'], [30, 'Nearly impossible']];
const asked = { what: 'perception', dc: null };
const askOf = (what) => (what.startsWith('save:') ? { skill: null, tool: null, ability: '', save: what.slice(5) }
  : what.startsWith('ab:') ? { skill: null, tool: null, ability: what.slice(3), save: null } : { skill: what, tool: null, ability: '', save: null });
const big = (w) => w.replace(/^./, (c) => c.toUpperCase());

/** Set the calculator to a check of the scene. */
export function showOdds(S, ask, dc) {
  Object.assign(asked, { what: ask.save ? `save:${ask.save}` : ask.skill && !ask.ability ? ask.skill : `ab:${ask.ability || 'dex'}`, dc });
  S.go('main');
  // While the campaign is got ready they stand folded under the board.
  const rest = document.querySelector('details[data-keep="scr:fold:numbers"]');
  if (rest) rest.open = true;
  const own = document.querySelector('details[data-keep="scr:fold:odds"]');
  if (own) own.open = true;
  document.querySelector('[data-scr-odds]')?.scrollIntoView({ block: 'center' });
}

const oddsPanel = (S) => selfPainting('data-scr-odds', () => {
  const ask = askOf(asked.what);
  const dc = asked.dc ?? usualDc(S.level);
  const odds = oddsOf(S.heroes, ask, dc, getState().tableRules, sources().equipment);
  const names = [...Object.keys(SKILLS).map((k) => [k, big(k)]), ...ABILITIES.map((a) => [`ab:${a}`, `${ABILITY_NAMES[a]} check`]), ...ABILITIES.map((a) => [`save:${a}`, `${ABILITY_NAMES[a]} save`])];
  return [el('span', { class: 'lvl' }, 'Can they do it?'),
    el('div', { class: 'scr-pair' }, pick('odds-what', 'What', names, asked.what, (v) => { asked.what = v; repaint('data-scr-odds'); }),
      el('div', { class: 'scr-line' }, el('span', { class: 'eyebrow' }, 'DC'), el('div', { class: 'stepper' }, btn('-', () => { asked.dc = Math.max(1, dc - 1); repaint('data-scr-odds'); }, { name: 'DC one lower', keep: 'scr:dc-' }),
        el('strong', { class: 'num', role: 'status' }, String(dc)), btn('+', () => { asked.dc = Math.min(40, dc + 1); repaint('data-scr-odds'); }, { name: 'DC one higher', keep: 'scr:dc+' })))),
    el('div', { class: 'btnrow scr-dcs' }, DCS.map(([n, word]) => btn(String(n), () => { asked.dc = n; repaint('data-scr-odds'); }, { pressed: n === dc, name: `DC ${n}, ${word.toLowerCase()}`, keep: `scr:dc:${n}` }))),
    odds.each.length ? el('div', { class: 'scr-table' }, el('p', { class: 'fine' }, el('strong', {}, `DC ${dc} ${askWords(ask)}. `), `${oddsWords(odds)}.${odds.each.length < 2 ? ''
      : ask.save ? ` All of them: ${percent(odds.all)}.` : ` One of them making it: ${percent(odds.any)}. As a group: ${percent(odds.group)}.`}`),
    el('table', {}, el('tbody', {}, odds.each.map((h) => el('tr', {}, el('th', { scope: 'row' }, h.name, el('small', {}, needWords(h))), el('td', {}, chance(h.p)))))))
      : fine('No heroes here yet.')];
}, { class: 'panel rivets scr-box' });

/* ------------------------------------------------------------------ */
/* rules at a glance                                                   */
/* ------------------------------------------------------------------ */

let conditions = null;
const table = (rows) => el('table', { class: 'scr-rules' }, el('tbody', {}, rows.map(([a, b]) => el('tr', {}, el('th', { scope: 'row' }, a), el('td', {}, b)))));
const RULES = [
  ['dc', 'Difficulty Classes', DCS.map(([n, w]) => [`DC ${n}`, w])],
  ['cover', 'Cover', [['Half', '+2 to AC and Dexterity saves'], ['Three-quarters', '+5 to AC and Dexterity saves'], ['Total', 'Cannot be targeted directly']]],
  ['light', 'Light', [['Dim light', 'Disadvantage on Perception checks that need sight'], ['Darkness', 'Those who look into it count as Blinded']]],
  ['rest', 'Harm and rest', [['Falling', '1d6 for each 10 feet, 20d6 at most'], ['Concentration', 'Constitution save, DC 10 or half the damage, 30 at most'],
    ['Exhaustion', 'Each level: 2 off every D20 Test and 5 feet off the Speed. The sixth is death'], ['Short Rest', 'One hour. Hit Dice may be spent'], ['Long Rest', 'Eight hours. All hit points and Hit Dice come back, and one level of Exhaustion goes']]],
  ['pace', 'On the road', Object.values(PACE).map((p) => [p.name, `${p.miles} miles a day. ${p.says}`])],
];
/** What this table plays in another way than the book, each with the way to its rule on Mechanics. */
function atThisTable() {
  const changed = (getState().tableRules?.list || []).filter((r) => r.differs);
  if (!changed.length) return null;
  // The book has only its own rules: of any other, where a setting starts is news too.
  const news = (r) => (s) => s.press && (s.differs || (r.state.on && r.source?.from !== 'srd'));
  const how = (r) => [r.secret ? 'Secret' : null, stateSays(r), ...r.settings.filter(news(r)).map((s) => `${s.says}: ${valueSays(s, s.now)}`)].filter(Boolean).join('. ');
  return fold('rule:here', `At this table (${changed.length})`, el('div', {}, fine('Below this stands what the book says. Here it is played another way:'),
    table(changed.map((r) => [btn(r.name, () => openAt('dm-mechanics', r.id), { name: `Open the rule: ${r.name}` }), how(r)]))), true);
}
function rulesPanel() {
  const list = el('div', {}, fine('Looking them up...'));
  const fill = () => list.replaceChildren(...conditions.map((c) => fold(`cond:${c.id}`, c.name, el('p', { class: 'fine scr-rule' }, c.text.replace(/_/g, '')))));
  const book = fold('rule:conditions', 'Conditions', list);
  // The file is asked for when the fold is opened, not at the start of every evening.
  const look = () => compendium('conditions').then((all) => { conditions = all; fill(); }, () => { list.replaceChildren(fine('They could not be read. Close this and open it again.')); });
  if (conditions) fill(); else book.addEventListener('toggle', () => { if (book.open && !conditions) look(); });
  return box('Rules at a glance', atThisTable(), ...RULES.map(([id, name, rows]) => fold(`rule:${id}`, name, table(rows), id === 'dc')), book);
}

/* What stands on the folds of a tab that fits: what is in them, in a line. */
function goesWords(S) {
  const { us, them } = sidesOf(S);
  return us.length && them.length ? forecastWords(forecast(us, them, fight.started ? fight.round : 0, getState().tableRules)) : 'It takes both sides to say.';
}
function hurtWords(S) {
  const low = S.heroes.filter((d) => d.hp.current * 2 <= d.hp.max);
  return low.length ? `${listed(low.map((d) => `${d.name} ${d.hp.current}/${d.hp.max}`))} ${low.length === 1 ? 'is' : 'are'} below half` : 'Nobody is below half. Hit points, spell slots';
}
const clockWords = (all) => listed([...all].sort((a, b) => b.filled / b.size - a.filled / a.size).map((c) => `${c.label} ${c.filled} of ${c.size}`), 2);

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

const share = (side) => { const max = side.reduce((n, x) => n + x.max, 0); return max ? percent(side.reduce((n, x) => n + Math.max(0, x.hp), 0) / max) : 'None'; };

/** While the DM sets up: what is still open in this scene, and where it is filled. */
function leftToDo(S) {
  const open = Object.keys(TABS).map((id) => [id, S.gaps.filter((g) => g.tab === id).length]).filter(([, n]) => n);
  return box('Still to do', open.length ? fine(`The book leaves ${S.gaps.length === 1 ? 'one thing' : `${S.gaps.length} things`} open in this scene. Fill them, or leave them out.`)
    : fine('This scene is ready. Press Run at the top to play it.'),
  el('div', { class: 'btnrow' }, open.map(([id, n], i) => btn(`${TABS[id]}: ${n} open`, () => S.go(id), { kind: i ? 'ghost small' : 'small', keep: `scr:todo:${id}` })),
    btn('Fill them at once', () => fillWith(S, [S.scene]), { off: !open.length, keep: 'scr:todo:all' })));
}

/** While it runs: the scene that is played, its words to read aloud, and its own tab. */
function playedNow(S) {
  // On a large screen they stand in the column of what is read.
  const aloud = isRead(S.scene.id) ? [] : S.found.aloud;
  const at = opensOn(S.scene);
  return box('Playing now', el('h3', {}, S.scene.name || 'No name'), aloud.map((p) => el('div', { class: 'scr-aloud' }, ...bookProse(p.text, S.scene, S.pages))),
    at === 'main' ? null : el('div', { class: 'btnrow' }, btn(`Go to ${TABS[at]}`, () => S.go(at), { kind: 'small', keep: 'scr:play' })));
}

/** Once opened they stand open, also after a look at another tab. */
let numbersOpen = false;

/** Before the campaign is played Main is a board (ui/life-row.js says which), and all the rest stands folded under it. */
export function mainTab(S) {
  if (fits(S)) return numbers(S);
  if (!S.board) return el('div', {}, waitingLine(S), numbers(S));
  const rest = fold('numbers', S.scene ? 'This scene in numbers, the odds and the rules' : 'The party in numbers, the odds and the rules', numbers(S), numbersOpen);
  rest.addEventListener('toggle', () => { if (rest.isConnected) numbersOpen = rest.open; });
  return el('div', {}, ...(S.board === 'bring-in' ? [bringInBoard(S)] : S.board === 'wind-down' ? [windDownBoard(S)] : S.board === 'put-away' ? [putAwayBoard(S)] : [waitingLine(S), getReadyBoard(S)]), rest);
}

function numbers(S) {
  const { on, us, them } = sidesOf(S);
  const up = us.filter((h) => h.hp > 0).length;
  const spells = S.heroes.map((d) => [d.name, slotsLeft(d)]).filter(([, w]) => w);
  const tiles = el('div', { class: 'scr-tiles' },
    statTile('Party', share(us), us.length ? `${up} of ${us.length} standing` : 'No heroes yet'),
    on ? statTile('Foes', share(them), `${them.filter((f) => f.hp > 0).length} of ${them.length} standing`) : statTile('Fight', them.length ? hardness(them.map((f) => ({ stat: f.stat })), S.heroes.map((d) => d.level)).word : 'None', them.length ? `${them.length} foes in this scene` : 'in this scene'),
    on ? statTile('Round', fight.started ? fight.round : 'Not yet', fight.started ? `${fight.combatants[fight.turn]?.name || 'Nobody'} is up` : 'Initiative is not rolled') : statTile('Checks', S.found.checks.length + S.found.traps.length, 'in this scene'),
    S.campaign ? statTile('Day', S.campaign.day || 1, deckDay(S.campaign, S.campaign.day || 1)) : null);
  const party = box('The party', drawChart(buildMetric('party', [], { seat: 'dm', heroes: chartHeroes() }), { id: 'scr-party' }),
    spells.length ? el('dl', { class: 'scr-slots' }, spells.flatMap(([n, w]) => [el('dt', {}, n), el('dd', {}, w)])) : null);
  const clocks = S.campaign?.clocks?.length ? box('Running out', drawChart(buildMetric('clocks', [], { campaign: S.campaign, seat: 'dm' }), { id: 'scr-clocks' }), btn('Move them', toWorld)) : null;
  if (fits(S)) {
    return work('main', { about: S.scene?.id, top: [waitingLine(S), tiles], left: S.scene ? playedNow(S) : null, right: fightLine(S), folds: [
      tuck('odds', 'Can they do it?', 'How likely any check or save is, for each hero', oddsPanel(S)),
      tuck('party', 'The party', hurtWords(S), party),
      tuck('hits', 'Who hits whom', 'How often each hero hits and is hit, and for how much', hitTable(S)),
      clocks && tuck('clocks', 'Running out', clockWords(S.campaign.clocks), clocks),
      tuck('rules', 'Rules at a glance', 'DCs, cover, light, rest, the road, conditions', rulesPanel())] });
  }
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, S.scene ? (S.run ? playedNow(S) : leftToDo(S)) : null, tiles, fightLine(S), party, hitTable(S)),
    el('div', { class: 'cockpit-rail' }, oddsPanel(S), clocks, rulesPanel()));
}

/* ------------------------------------------------------------------ */
/* Combat                                                              */
/* ------------------------------------------------------------------ */

const counts = new Map();       // scene and foe -> how many, when the DM changed it

const foeKey = (S, f) => `${S.scene.id}:${f.id}`;
const foeCount = (S, f) => counts.get(foeKey(S, f)) ?? (f.named ? 0 : f.count);
const foesChosen = (S) => foesHere(S).map((f) => ({ ...f, n: foeCount(S, f) })).filter((f) => f.n);
/** The fight of this scene made to fit the party, as core/fit.js works it out, or null. */
export const fitHere = (S) => fitFight(foesChosen(S).map((f) => ({ id: f.id, name: f.m.name, stat: f.m, count: f.n })), S.heroes.map((d) => d.level));
/** Have these many of them. A `line` that a model wrote of it goes with them. */
export async function setFit(S, page, how, line = null) {
  await S.write(page, (now) => { const next = setCounts(now, how); return line ? keepLine(next, line) : next; });
  Object.keys(how).forEach((id) => counts.delete(`${page.id}:${id}`));
}
/** Those of them of whose kind none is in the fight yet. */
export const foesWaiting = (S) => (S.scene ? foesChosen(S).filter((f) => !fight.combatants.some((c) => c.monsterId === f.m.id)) : []);

/** Put the foes of the scene in the fight, as many as the DM said. `heroes` come in with them. */
async function foesIn(S, chosen = foesChosen(S), heroes = []) {
  if (!chosen.length) { toast('Say how many of them', 'warn'); return; }
  if (await bringToFight(() => { heroes.filter((ch) => !fight.combatants.some((c) => c.characterId === ch.id)).forEach((ch) => addCharacter(ch, S.ctx.sources())); chosen.forEach((f) => addMonsters(f.m, f.n)); })) toast(`In the fight: ${chosen.map((f) => `${f.n} ${f.m.name}`).join(', ')}`, 'ok');
}

/** The foes of the scene as the DM counted them, for another tab: [{ id, m, n, in }]. `in` is how many of that kind stand in the fight. One the text only names has no number yet: n is 0. */
export const countFoe = (S, f, n) => { counts.set(foeKey(S, f), Math.max(0, Math.min(20, n))); S.redraw(); };
export const foesListed = (S) => (S.scene ? foesHere(S).map((f) => ({ ...f, n: foeCount(S, f) })).map((f) => ({ ...f, in: fight.combatants.filter((c) => c.monsterId === f.m.id).length })) : []);
/** One kind of them into the fight, with as many as the DM said, and stay on the tab. */
export const foeIn = (S, f) => S.act(() => foesIn(S, [f]));

/** What the row at the top (ui/life-row.js) does with the fight, all of it on Combat. */
export const fightHands = (S) => ({
  foes: async () => {
    S.go('combat');
    // At a table only who came. Without one, everybody of this campaign.
    const here = new Set(heroesFor(S.campaign).filter((h) => h.here).map((h) => h.id));
    await S.act(() => foesIn(S, foesWaiting(S), (getState().characters || []).filter((c) => here.has(c.id))));
  },
  fight: async () => { S.go('combat'); await startFight(); S.redraw(); },
  // The step is on the screen at once. What it ended on a hero is saved after it.
  turn: async () => { const step = turn(1); S.redraw(); await step; S.redraw(); },
});

/* The fight of a scene, tried out: sim/tryout.js. Kept for the foes and the party it was asked for. */
let tried = { key: null, lines: [], busy: false };
const triedFor = (S, chosen) => JSON.stringify([S.scene.id, chosen.map((f) => [f.id, f.n]), S.heroes.map((d) => [d.classId, d.level])]);
async function tryOut(S, chosen) {
  const key = triedFor(S, chosen);
  tried = { key, lines: [], busy: true };
  S.redraw();
  let lines;
  try {
    const [{ tryFight, tryWords }, { load, theCampaign }] = await Promise.all([import('../../sim/tryout.js'), import('../../sim/judge.js')]);
    const [known, base] = await Promise.all([load(), theCampaign('written-1')]);
    lines = tryWords(await tryFight({ ...known, base, name: S.scene.name || 'This fight', foes: chosen.map((f) => ({ id: f.m.id, count: f.n })), own: chosen.map((f) => f.m),
      heroes: S.heroes.map((d) => ({ classId: d.classId, level: d.level })), pause: () => new Promise((done) => { setTimeout(done); }) }));
  } catch (err) { lines = [`It could not be tried. ${err.message}`]; }
  if (tried.key !== key) return;       // other foes by now
  tried = { key, lines, busy: false };
  S.redraw();
}

/** The rows of the scene's tables that bring somebody. One comes, so the DM presses it, and the numbers above are that row's. */
function tableRows(S) {
  const foes = foesHere(S);
  const rows = tableFoes(S.scene).map((r) => ({ ...r, foes: r.foes.filter((f) => foes.some((x) => x.id === f.id)) })).filter((r) => r.foes.length);
  if (!rows.length) return null;
  const take = (r) => {
    const how = new Map(r.foes.map((f) => [f.id, f.dice ? Math.max(1, Math.min(20, roll(f.dice).total)) : f.count]));
    const inTable = new Set(rows.flatMap((x) => x.foes.map((f) => f.id)));
    for (const f of foes) if (how.has(f.id) || (inTable.has(f.id) && f.named)) counts.set(foeKey(S, f), how.get(f.id) || 0);
    toast(`From the table: ${[...how].map(([id, n]) => `${n} ${foes.find((x) => x.id === id).m.name}`).join(', ')}`, 'ok');
    S.redraw();
  };
  return fold('foe-rows', `From the table (${rows.length})`, rows.map((r) => el('div', { class: 'desk-row foe-row' }, el('span', { class: 'grow' }, r.text), btn('This one', () => take(r), { name: `This row: ${r.text}`, keep: `scr:foe-row:${r.key}` }))), !foesChosen(S).length);
}

function sceneFoes(S) {
  const foes = foesHere(S);
  if (!foes.length) return null;
  const key = (f) => foeKey(S, f);
  const count = (f) => foeCount(S, f);
  const set = (f, n) => { counts.set(key(f), Math.max(0, Math.min(20, n))); S.redraw(); };
  const chosen = foesChosen(S);
  const fit = S.run ? null : fitHere(S);
  const { xp, word } = hardness(chosen.map((f) => ({ stat: f.m, count: f.n })), S.heroes.map((d) => d.level));
  return box('Foes of this scene', foes.map((f) => el('div', { class: 'desk-row' },
    el('div', { class: 'stepper' }, btn('-', () => set(f, count(f) - 1), { name: `One fewer: ${f.m.name}`, keep: `scr:foe-:${f.id}` }), el('strong', { class: 'num' }, String(count(f))),
      btn('+', () => set(f, count(f) + 1), { name: `One more: ${f.m.name}`, keep: `scr:foe+:${f.id}` })),
    el('button', { type: 'button', class: 'book-link grow', 'data-tells': `foe:${f.id}`, onClick: () => openMonster(f.id) }, f.m.name),
    el('span', { class: 'muted fine' }, `CR ${f.m.crText ?? f.m.cr ?? '?'}${f.with ? '. Stands with the party' : f.named ? '. Only named here' : ''}`),
    f.dice ? btn(`Roll ${f.dice}`, () => { const n = Math.max(1, Math.min(20, roll(f.dice).total)); toast(`${f.dice}: ${n} ${f.m.name}`, 'ok'); set(f, n); }, { name: `Roll how many: ${f.m.name}, ${f.dice}`, keep: `scr:foe-dice:${f.id}` }) : null,
    f.with ? el('p', { class: 'muted fine foe-with' }, `"${f.with}" If it turns on them, say how many.`) : null)),
  tableRows(S),
  S.heroes.length && chosen.length ? fine(`${word} for this party, ${xp.toLocaleString()} XP.`) : null,
  fit ? el('p', { class: 'fine' }, `To fit the party: ${fitWords(fit)} `, btn('Do that', () => S.act(() => setFit(S, S.scene, fit.counts)), { name: 'Fit the fight to the party', keep: 'scr:fit' })) : null,
  !S.run && tried.key === triedFor(S, chosen) ? el('div', { role: 'status' }, tried.busy ? fine('The fight is being tried out.') : tried.lines.map((t) => fine(t))) : null,
  el('div', { class: 'btnrow' }, btn('Put them in the fight', () => S.act(() => foesIn(S)), { kind: 'small', keep: 'scr:foes' }),
    !S.run && S.heroes.length && chosen.length ? btn('Try it out', () => tryOut(S, chosen), { name: 'Try this fight out in the test campaign', keep: 'scr:try', off: tried.busy && tried.key === triedFor(S, chosen) }) : null));
}

let adding = false;       // the DM puts this fight together by hand, in Run

const said = (name, list) => (list.length ? el('div', {}, el('h4', { class: 'eyebrow' }, name), list.map((t) => el('p', { class: 'scr-said' }, t))) : null);

export function combatTab(S) {
  const turns = [...keptLines(S, 'combat'), ...gapList(S, 'combat')];
  const { waves, ways } = S.found;
  const saysNothing = !turns.length && !waves.length && !ways.length;
  const foes = S.scene ? sceneFoes(S) : null;
  const whenItTurns = !saysNothing || S.scene ? box('When it turns', said('More of them, and alarms', waves), said('Another way out of it', ways), ...turns,
    saysNothing ? fine(S.run ? 'Nothing is written down for this fight.' : 'This scene has no foes, so there is nothing to fill.') : null, ownLine(S, 'combat')) : null;
  const board = S.campaign?.mapId && fight.combatants.length ? boardPanel(S.campaign) : null;
  const prep = S.campaign && hasPrep(S.campaign) ? stagePrep(S.campaign, (t) => deploy(S, t)) : null;
  // First on the tab, for the damage field is the first one there.
  const runs = [...ritualNotes(S.redraw), dress(runnerPanel({ characters: getState().characters || [], sources: S.ctx.sources(), monsters: S.ctx.monsters, redraw: S.redraw, desk: deskHere() }), S)];
  if (fits(S)) {
    // Who joins late is behind a fold: the list has the height there is.
    const builder = runs.at(-1).querySelector(':scope > .builder');
    builder?.remove();
    // Before anybody rolls, what the DM came for stands in the work: the foes of the scene, or while there is none, whoever can be added.
    // Whoever adds one mostly adds another, so what they add with stays there until the fight begins.
    const wait = foes && foesWaiting(S).length;
    adding = !fight.started && !wait && (adding || fight.combatants.every((c) => c.side === 'ally'));
    const first = fight.started ? null : wait ? foes : builder && adding ? box('Add to the fight', builder) : null;
    const kept = linesOf(S.scene || {}).filter((l) => l.tab === 'combat').map((l) => (l.when ? `If ${l.when}` : l.text));
    return work('combat', { about: S.scene?.id, left: [...runs, first], right: isLarge() ? whenItTurns : null, folds: [
      isLarge() ? null : tuck('turns', 'When it turns', saysNothing ? 'Nothing is written down' : listed([...waves, ...ways, ...kept], 2), whenItTurns),
      tuck('goes', 'How the fight goes', goesWords(S), fightLine(S)),
      foes && foes !== first && tuck('foes', 'Foes of this scene', listed(foesHere(S).map((f) => (f.count > 1 ? `${f.count} ${f.m.name}` : f.m.name))), foes),
      first?.contains(builder) ? null : tuck('add', 'Add to the fight', fight.started ? 'A hero, a monster, or somebody who is in no book. And where it is' : 'A hero, a monster, or somebody who is in no book', builder),
      tuck('things', 'Monsters of your own', listed(thingsOf(S.scene || {}, 'foe').map((x) => x.name)), thingsBox(S, 'foe')),
      tuck('board', 'Board', 'Who stands where on the map', board),
      S.prepared && tuck('prepared', 'Prepared fights', 'Fights you built before tonight', S.prepared()),
      tuck('prep', 'Prep sheet', 'What you wrote for tonight', prep)] });
  }
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, runs, fightLine(S)),
    el('div', { class: 'cockpit-rail' }, foes, thingsBox(S, 'foe'), whenItTurns,
      S.prepared ? fold('prepared', 'Prepared fights', S.prepared()) : null, board ? fold('board', 'Board', board, true) : null, prep ? fold('prep', 'Prep sheet', prep) : null));
}

/** A prepared fight, off the prep sheet. True when any of it is there. */
function deploy(S, t) {
  const all = (t.monsters || []).map((m) => ({ m: desk.monsterOf(m.monsterId, S.ctx.monsters), n: m.count })).filter((x) => x.m);
  all.forEach((x) => addMonsters(x.m, x.n));
  toast(all.length ? `${t.name} is in the fight` : 'None of those monsters are in the bestiary any more', all.length ? 'ok' : 'warn');
  S.redraw();
  return all.length > 0;
}
