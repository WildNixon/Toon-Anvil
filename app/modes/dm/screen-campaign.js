/**
 * The last tab of the DM's one screen: the campaign. The chapters with how
 * ready each is, what runs out, who wants what, the house rules, and what comes
 * if nobody stops it. And getting ready: the app's lines for all that the book
 * leaves open, or a model on this computer that writes them.
 */

import { el, getState, toast } from '../../core/store.js';
import { newClock } from '../../core/campaign.js';
import { fillClock, isFull, strikesOf, turnDay } from '../../core/strikes.js';
import { newId } from '../../core/pages.js';
import { DRAFT_MOST, adventuresIn, chapterOf, draftAsk, keepLine, offerFor, openGaps, putDrafts, readDraft, readiness, sceneOf, screenOf, setOpens, TABS, isTab, unskipAll } from '../../core/screen.js';
import { buildMetric } from '../../core/chartdata.js';
import { draw as drawChart } from '../../ui/charts/index.js';
import { statTile } from '../../ui/kit.js';
import { THINGS, ideasOf } from '../../core/scene-things.js';
import { canWrite, lastTrouble, writeAll, writingNow } from './screen-model.js';
import { inventOne } from './screen-things.js';
import { clockSet } from './strikes.js';
import { hasQuests, stageQuests } from './quests.js';
import { eventsOf } from './days.js';
import { lineOf } from '../../core/timeline.js';
import { goTo, bookLink, named, openAt } from './shared.js';
import { heroesHere } from '../../core/session.js';
import { calledAt, readyThings } from '../../core/trackers.js';
import { allCounts, press } from './counting.js';
import { state as fight } from './runner.js';
import { go } from '../../app.js';
import { box, btn, fine, fold, line, pick } from './screen-parts.js';

const typed = { clock: '', rule: '' };

/* ------------------------------------------------------------------ */
/* the counters                                                        */
/* ------------------------------------------------------------------ */

// What campaigns count. Each is an ordinary clock, as the Deck has them.
const COUNTERS = [['Water', 8], ['Food', 8], ['Suspicion', 6], ['Riders behind them', 6], ['Nights until', 7], ['Hope', 6]];

function clocksBox(S) {
  const clocks = S.campaign.clocks || [];
  const set = (c, n) => S.act(async () => {
    let did = null;
    if (await S.save((now) => { did = fillClock(now, c.id, n); }) && did) await clockSet(S.campaign, did, S.adopt);
  });
  const add = (label, size) => S.save((c) => { c.clocks = [...(c.clocks || []), newClock(label, size)]; });
  return box('Counters', drawChart(buildMetric('clocks', [], { campaign: S.campaign, seat: 'dm' }), { id: 'scr-camp-clocks' }),
    clocks.map((c) => el('div', { class: 'desk-row' }, el('strong', { class: 'grow' }, c.label), el('span', { class: 'num' }, `${c.filled} of ${c.size}`),
      btn('-', () => set(c, c.filled - 1), { name: `${c.label}, one back`, keep: `scr:clk-:${c.id}`, off: !c.filled }), btn('+', () => set(c, c.filled + 1), { name: `${c.label}, one on`, keep: `scr:clk+:${c.id}`, off: isFull(c) }))),
    S.run ? null : el('div', {}, fine('Every campaign counts something else. Pick one, or name your own.'),
      el('div', { class: 'btnrow' }, COUNTERS.filter(([n]) => !clocks.some((c) => c.label === n)).map(([n, size]) => btn(n, () => add(n, size), { name: `Count ${n.toLowerCase()}`, keep: `scr:count:${n}` }))),
      el('div', { class: 'scr-pair' }, line('clock', 'Another', typed.clock, (v) => { typed.clock = v; }, { long: 60, hint: 'The flood rises' }),
        btn('Count it', async () => { if (!typed.clock.trim()) { toast('Give it a name', 'warn'); return; } if (await add(typed.clock.trim(), 6)) { typed.clock = ''; S.redraw({ fresh: true }); } }, { kind: 'small', keep: 'scr:clock:add' }))),
    el('div', { class: 'btnrow' }, btn('One day on', async () => {
      let struck = [];
      if (await S.save((c) => { struck = turnDay(c); })) await S.dayTurned(struck);
    }, { kind: 'small', keep: 'scr:day' }), btn('All about them on the Deck', () => S.ctx.goToLens('deck'))));
}

/* ------------------------------------------------------------------ */
/* what the table counts                                               */
/* ------------------------------------------------------------------ */

/** Stress, a standing, a doom: rules of the table that hold a number. They are made on the page Mechanics. */
function countsBox(S) {
  const inFight = fight.started ? (fight.combatants || []).map((c) => c.characterId).filter(Boolean) : [];
  const { heroes } = heroesHere(getState().characters || [], inFight);
  const step = (rule, hero, by) => press(S.campaign, rule, hero, by, { fight });
  const rows = allCounts(getState(), heroes, step, (rule) => (S.run ? null
    : btn('Change it', () => openAt('dm-mechanics', rule.own ? `change:${rule.id}` : rule.id), { name: `Change ${rule.name}` })));
  // A thing that grows by level waits for the DM's press, and that is on Mechanics.
  for (const { rule, hero, item, level, height } of readyThings(getState().tableRules, S.campaign.tableRules?.own, heroes)) {
    rows.push(el('div', { class: 'count-row is-thing' }, el('span', { class: 'grow' }, `${hero.name || 'Unnamed'} is level ${level}: ${item.name} can become more. ${calledAt(height)}`),
      btn('Open it', () => openAt('dm-mechanics', rule.id), { name: `Open ${rule.name}` })));
  }
  if (S.run && !rows.length) return null;
  return box('Counts', rows.length ? rows : fine('You count nothing yet.'),
    S.run ? null : el('div', { class: 'btnrow' }, btn('Make a count', () => openAt('dm-mechanics', 'make'), { kind: 'small', keep: 'scr:makecount' })));
}

/* ------------------------------------------------------------------ */
/* the house rules                                                     */
/* ------------------------------------------------------------------ */

const houseOf = (c) => (Array.isArray(screenOf(c).house) ? screenOf(c).house : []).filter((r) => r && typeof r === 'object' && typeof r.text === 'string');

/** The rules the app does count by are on their own page. */
function appRules() {
  const n = (getState().tableRules?.list || []).filter((r) => r.differs).length;
  return el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, n ? `The app counts by the book with ${n} change${n === 1 ? '' : 's'}.` : 'The app counts by the book.'),
    btn('Open Mechanics', () => go('dm-mechanics'), { keep: 'scr:mechanics' }));
}

function houseBox(S) {
  const rules = houseOf(S.campaign);
  const save = (make) => S.save((c) => { c.screen = { ...(c.screen || {}), house: make(houseOf(c)) }; });
  const shown = S.run ? rules.filter((r) => r.on !== false) : rules;
  return box('House rules', shown.length ? shown.map((r) => (S.run ? el('p', { class: 'scr-said' }, r.text) : el('div', { class: 'desk-row' }, el('label', { class: 'talk-tick grow' },
    el('input', { type: 'checkbox', checked: r.on !== false, 'data-keep': `scr:house:${r.id}`, onChange: (e) => { const on = e.target.checked; save((all) => all.map((x) => (x.id === r.id ? { ...x, on } : x))); } }), el('span', {}, r.text)),
  btn('Remove', () => save((all) => all.filter((x) => x.id !== r.id)), { name: `Remove the rule: ${r.text.slice(0, 60)}` })))) : fine('None written here.'),
  S.run ? null : el('div', { class: 'scr-pair' }, line('house', 'Another', typed.rule, (v) => { typed.rule = v; }, { hint: 'A flask may be drunk as a Bonus Action' }),
    btn('Add it', async () => {
      const text = typed.rule.trim();
      if (!text) { toast('Write the rule first', 'warn'); return; }
      const id = newId('hr');
      if (await save((all) => [...all.filter((x) => x.id !== id), { id, text, on: true }])) { typed.rule = ''; S.redraw({ fresh: true }); }
    }, { kind: 'small', keep: 'scr:house:add' })), S.run ? null : fine('A reminder for you. The app does not count by what is written here.'),
    appRules());
}

/* ------------------------------------------------------------------ */
/* what comes                                                          */
/* ------------------------------------------------------------------ */

function comingBox(S) {
  const clocks = (S.campaign.clocks || []).filter((c) => !isFull(c));
  const daily = clocks.filter((c) => c.advanceOnDay);
  const today = Number(S.campaign.day) || 1;
  const rows = [...daily.map((c) => ({ day: today + (c.size - c.filled), text: `${c.label} is full` })),
    ...clocks.filter((c) => Number.isInteger(c.dueDay) && c.dueDay > today).map((c) => ({ day: c.dueDay, text: `${c.label} strikes` })),
    ...eventsOf(S.campaign).filter((p) => p.day > today).map((p) => ({ day: p.day, text: lineOf(p) }))].sort((a, b) => a.day - b.day).slice(0, 8);
  const slow = clocks.filter((c) => !c.advanceOnDay && !Number.isInteger(c.dueDay) && strikesOf(c).length);
  return box('If nobody stops it', rows.length ? el('ol', { class: 'scr-coming' }, rows.map((r) => el('li', {}, el('span', { class: 'num' }, r.day === today + 1 ? 'Tomorrow' : `In ${r.day - today} days`), ' ', named(r.text))))
    : fine('Nothing is on its way. A counter that moves each day, or a day you plan for on the Deck, stands here.'),
  slow.length ? fine(`Waiting for your hand: ${slow.map((c) => c.label).join(', ')}.`) : null);
}

/* ------------------------------------------------------------------ */
/* getting it ready                                                    */
/* ------------------------------------------------------------------ */

/** Keep the app's line for each gap of these scenes that is open and has no draft. */
async function fillWith(S, scenes) {
  let n = 0;
  await S.act(async () => {
    for (const page of scenes) {
      const waits = new Set(S.draftsOf(page).map((d) => d.id));
      const gaps = openGaps(page).filter((g) => !waits.has(g.id));
      // One after the other: each is a save of its own page.
      // eslint-disable-next-line no-await-in-loop
      if (gaps.length) { await S.write(page, (now) => gaps.reduce((p, g) => keepLine(p, { ...g, text: offerFor(g, { level: S.level }), by: 'app' }), now)); n += gaps.length; }
    }
  });
  toast(n ? `${n} line${n === 1 ? '' : 's'} filled in. Change what does not fit.` : 'Nothing was open', n ? 'ok' : 'info');
}

/** Ask the model for the open gaps of these scenes, a few at a time. What it writes waits for the DM. */
function draftWith(S, scenes) {
  const jobs = scenes.map((page) => ({ page, gaps: openGaps(page).filter((g) => !S.draftsOf(page).some((d) => d.id === g.id)) }))
    .flatMap((x) => Array.from({ length: Math.ceil(x.gaps.length / DRAFT_MOST) }, (_, i) => ({ page: x.page, gaps: x.gaps.slice(i * DRAFT_MOST, (i + 1) * DRAFT_MOST) })))
    .map(({ page, gaps }) => {
      const ask = draftAsk(page, gaps, { level: S.level, about: S.root?.name || S.campaign?.name || '' });
      return { ask: { system: ask.system, prompt: ask.prompt }, use: async (text) => {
        const { drafts, opens } = readDraft(text, ask.gaps);
        // Its tab is an offer too: it is taken only where the DM chose none.
        if (drafts.length) await S.write(page, (now) => { const next = putDrafts(now, drafts); return opens && !isTab(next.run?.opens) ? { ...next, draftOpens: opens } : next; });
        return drafts.length;
      } };
    });
  if (!jobs.length) { toast('Nothing is open that has no draft', 'info'); return; }
  writeAll(jobs, S.redraw);
}

function readyBox(S) {
  if (!S.scene) return null;
  const chapter = S.chapter;
  const n = readiness(chapter.scenes);
  const here = S.gaps.length;
  const now = writingNow();
  const ideas = ideasOf(S.scene);
  return box('Getting ready', el('div', { class: 'scr-tiles' }, statTile('From the book', n.book, 'in this chapter'), statTile('Yours', n.dm, 'lines'), statTile('Filled in', n.app + n.ai, 'by the app or a model'), statTile('Open', n.open, n.waiting ? `${n.waiting} with a draft` : 'to fill')),
    fine('First comes what the book says. The app has a line for each thing it leaves open, and a model on this computer can write better ones. Nothing of either is on the screen while you play until you keep it.'),
    el('div', { class: 'btnrow' }, btn(here ? `Fill this scene (${here})` : 'This scene is full', () => fillWith(S, [S.scene]), { kind: 'small', off: !here, keep: 'scr:fill:scene' }),
      btn('Fill the whole chapter', () => fillWith(S, chapter.scenes), { off: !n.open, keep: 'scr:fill:chapter' })),
    now ? el('div', { class: 'strip', role: 'status' }, el('span', { class: 'grow' }, `The model writes: ${now.done} of ${now.of}`), btn('Stop', () => { now.stop = true; toast('It stops after this one'); }))
      : canWrite() ? el('div', {}, el('div', { class: 'btnrow' }, btn('Draft this scene with the model', () => draftWith(S, [S.scene]), { off: !here, keep: 'scr:draft:scene' }), btn('Draft the chapter', () => draftWith(S, chapter.scenes), { off: !n.open, keep: 'scr:draft:chapter' })),
        el('div', { class: 'btnrow' }, el('span', { class: 'muted' }, 'Something new for this scene:'), Object.entries(THINGS).map(([kind, name]) => btn(`Draft a ${name}`, () => inventOne(S, kind), { keep: `scr:new:${kind}` }))),
        ideas.length ? fine(`Waiting for you: ${ideas.map((x) => x.name).join(', ')}. Monsters are on Combat, items and maps on Out of combat.`) : null)
        : el('div', {}, fine('No model runs on this computer. With one, it can draft what is open. The pages of a book go to no other computer.'),
          fine('A key works too, for what needs no page: Anthropic, OpenAI or OpenRouter invents monsters, items and maps from your few words, OpenRouter, OpenAI or Retro Diffusion draws them, and ElevenLabs makes a sound.'),
          el('div', { class: 'btnrow' }, btn('Keys and services', () => goTo('settings')))),
    lastTrouble() ? el('div', { class: 'strip is-trouble', role: 'alert' }, lastTrouble()) : null,
    el('div', { class: 'scr-pair' }, pick('opens', 'This scene opens on', [['', `As the scene is: ${TABS[S.opensBy]}`], ...['combat', 'out', 'talk', 'main'].map((t) => [t, TABS[t]])], isTab(S.scene.run?.opens) ? S.scene.run.opens : '', (v) => S.page((now) => setOpens(now, v)))),
    isTab(S.scene.draftOpens) && !isTab(S.scene.run?.opens) && S.scene.draftOpens !== S.opensBy ? el('p', { class: 'fine' }, `The model would open it on ${TABS[S.scene.draftOpens]}. `, btn('Do that', () => S.page((now) => setOpens(now, now.draftOpens)))) : null,
    S.scene.run?.skip?.length ? el('p', { class: 'fine' }, `${S.scene.run.skip.length} left out here. `, btn('Ask me again', () => S.page(unskipAll))) : null);
}

/* ------------------------------------------------------------------ */
/* the chapters                                                        */
/* ------------------------------------------------------------------ */

const KIND = { fight: 'Fight', road: 'Road', talk: 'Talk', explore: 'Look around' };

function chaptersBox(S) {
  if (!S.scenes.length) return null;
  const roots = adventuresIn(S.pages);
  const own = S.pages.some((p) => ['lore', 'place'].includes(p.kind) && !p.adventure && !p._error);
  const tops = [...new Set(S.scenes.map((p) => chapterOf(S.scenes, p.id)))];
  const inside = (top) => S.scenes.filter((p) => chapterOf(S.scenes, p.id) === top);
  const row = (p) => el('li', { style: `--in:${Math.min(Math.max((p.depth || 1) - 1, 0), 5)}` }, el('button', { type: 'button', class: 'book-link', 'aria-current': p.id === S.scene?.id ? 'true' : null, onClick: () => S.pickScene(p.id) }, p.name || 'No name'),
    ' ', el('span', { class: 'muted fine' }, KIND[sceneOf(p).kind], S.run ? '' : (() => { const n = openGaps(p).length; return n ? `, ${n} open` : ''; })()));
  return box('Chapters', roots.length + own > 1 ? pick('root', 'The adventure', [...roots.map((r) => [r.id, r.name]), ...(own ? [['own', 'My own pages']] : [])], S.root?.id || 'own', (v) => S.pickRoot(v)) : null,
    tops.map((top) => { const mine = inside(top); return mine.length === 1 ? el('ul', { class: 'scr-chapters' }, row(top)) : fold(`chapter:${top.id}`, `${top.name} (${mine.length})`, el('ul', { class: 'scr-chapters' }, mine.map(row)), mine.some((p) => p.id === S.scene?.id)); }));
}

export function campaignTab(S) {
  if (!S.campaign) return box('No campaign yet', fine('The Deck is where one begins. The fight and the odds work without it.'), btn('To the Deck', () => S.ctx.goToLens('deck'), { kind: 'small' }));
  const factions = S.campaign.factions || [];
  const secrets = S.pages.filter((p) => (p.adventure && /\b(?:secrets?|the truth|background|behind the scenes)\b/i.test(p.name || '') && p.within === S.root?.id));
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, S.run ? null : readyBox(S), clocksBox(S), countsBox(S), comingBox(S),
    factions.length ? box('The factions', drawChart(buildMetric('standings', [], { campaign: S.campaign, seat: 'dm', form: 'diverging' }), { id: 'scr-factions' })) : null),
  el('div', { class: 'cockpit-rail' }, chaptersBox(S), hasQuests(S.campaign) ? stageQuests(S.campaign) : null,
    secrets.length ? box('What only you know', secrets.slice(0, 12).map((p) => el('p', { class: 'scr-said' }, bookLink('pages', p.id, p.name || 'No name')))) : null,
    houseBox(S), box('People', S.people.length ? S.people.slice(0, 12).map((p) => el('p', { class: 'scr-said' }, bookLink('people', p.id, p.name || 'No name'))) : fine('Nobody yet.'),
      S.people.length > 12 ? fine(`And ${S.people.length - 12} more in the World book.`) : null)));
}
