/**
 * A place, the nearest of the three heights of the Campaign tab: how ready it
 * is, what the book says, who is there, and the chapters. Getting ready is the
 * app's lines for all that the book leaves open, or a model that writes them.
 *
 * And four parts of the world that the Deck did not have: what comes if nobody
 * stops it, what the table counts, the house rules, and the counters many
 * campaigns want. deck.js puts them where they belong.
 */

import { el, getState, giveBack, keepsPlace, toast } from '../../core/store.js';
import { dataFile } from '../../core/db.js';
import { isFull, strikesOf } from '../../core/strikes.js';
import { newId, partsOf } from '../../core/pages.js';
import { peopleOf, regionOf, regionsOf } from '../../core/heights.js';
import { DRAFT_MOST, adventuresIn, chapterOf, draftAsk, keepLine, noticedWaits, numbersOf, oddNumber, offerFor, openGaps, putDrafts, wordsOf, readDraft, readiness, sceneOf, screenOf, setOpens, TABS, isTab, unskipAll } from '../../core/screen.js';
import { bookProse } from './crossrefs.js';
import { statTile } from '../../ui/kit.js';
import { THINGS, ideasOf, thingsOf } from '../../core/scene-things.js';
import { FILL, canWrite, lastTrouble, priceWords, staysHere, whoDoes, writeAll, writingNow } from './screen-model.js';
import { lotStrip } from './lots.js';
import { dealName, goesOut } from '../../core/providers.js';
import { inventOne } from './screen-things.js';
import { along } from './voice.js';
import { openQuests, stageQuests } from './quests.js';
import { eventsOf } from './days.js';
import { lineOf } from '../../core/timeline.js';
import { goTo, bookLink, named, openAt, openOnDeck } from './shared.js';
import { heroesHere } from '../../core/session.js';
import { RULE_FILE, joinRules } from '../../core/tablerules.js';
import { calledAt, readyThings } from '../../core/trackers.js';
import { allCounts, press } from './counting.js';
import { state as fight } from './runner.js';
import { goHeight } from './heights.js';
import { personRow } from './region.js';
import { fits, listed, tuck, work } from './desk-fit.js';
import { isRead } from './desk-read.js';
import { noScene } from './screen-scene.js';
import { go } from '../../app.js';
import { box, btn, fine, fold, line, pick } from './screen-parts.js';

const typed = { rule: '' };

/* ------------------------------------------------------------------ */
/* the counters                                                        */
/* ------------------------------------------------------------------ */

// What campaigns count. Each is an ordinary clock.
const COUNTERS = [['Water', 8], ['Food', 8], ['Suspicion', 6], ['Riders behind them', 6], ['Nights until', 7], ['Hope', 6]];

/** One press for each of them that is not counted yet. `add(label, size)` starts it. */
export function counterButtons(clocks, add) {
  return el('div', { class: 'btnrow counters' }, el('span', { class: 'muted fine' }, 'Or one that many campaigns count:'),
    COUNTERS.filter(([n]) => !clocks.some((c) => c.label === n)).map(([n, size]) => btn(n, () => add(n, size), { name: `Count ${n.toLowerCase()}`, keep: `scr:count:${n}` })));
}

/* ------------------------------------------------------------------ */
/* what the table counts                                               */
/* ------------------------------------------------------------------ */

/** Stress, a standing, a doom: rules of the table that hold a number. They are made on the page Mechanics.
 * On the world, and while the session runs on the place as well. */
export function countsBox(S) {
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
  // Where nothing is counted there is nothing to press: the first one is made on Mechanics.
  if (!rows.length) return null;
  return box('Counts', rows,
    S.run ? null : el('div', { class: 'btnrow' }, btn('Make a count', () => openAt('dm-mechanics', 'make'), { kind: 'small', keep: 'scr:makecount' })));
}

/* ------------------------------------------------------------------ */
/* the house rules                                                     */
/* ------------------------------------------------------------------ */

export const houseOf = (c) => (Array.isArray(screenOf(c).house) ? screenOf(c).house : []).filter((r) => r && typeof r === 'object' && typeof r.text === 'string');

/** The rules the app does count by are on their own page. */
function appRules() {
  const n = (getState().tableRules?.list || []).filter((r) => r.differs).length;
  return el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, n ? `The app counts by the book with ${n} change${n === 1 ? '' : 's'}.` : 'The app counts by the book.'),
    btn('Open Mechanics', () => go('dm-mechanics'), { keep: 'scr:mechanics' }));
}

// A campaign that has changed none of them has no list in the state: then it is the list of the book.
let ofBook = null;
function rulesHere(S) {
  const rules = getState().tableRules;
  if (rules?.list?.length) return rules;
  if (!ofBook) {
    ofBook = {};
    dataFile(RULE_FILE).then((book) => { ofBook = joinRules(book); S.redraw(); }, () => { ofBook = null; });
  }
  return ofBook;
}

/** The rule of the app that a line is about, or the choice of one. The likely ones stand first. */
function ruleOf(S, r, save) {
  const rules = rulesHere(S);
  if (!rules?.list?.length) return null;
  const tied = rules.get(r.rule);
  if (tied) {
    return [el('span', { class: 'muted fine' }, tied.state.on ? 'The app counts by it' : 'The app has this rule, and it is off'),
      btn(`Open ${tied.name}`, () => openAt('dm-mechanics', tied.id), { name: `Open the rule ${tied.name}`, keep: `scr:house-rule:${r.id}` }),
      btn('Untie', () => save((all) => all.map(({ rule, ...x }) => (x.id === r.id ? x : { ...x, ...(rule ? { rule } : {}) }))), { name: `No rule of the app for: ${r.text.slice(0, 60)}` })];
  }
  const words = r.text.toLowerCase().match(/[a-z]{4,}/g) || [];
  const near = (rule) => { const all = `${rule.name} ${rule.says}`.toLowerCase(); return words.filter((w) => all.includes(w)).length; };
  const list = rules.list.map((rule) => [rule, near(rule)]).sort((a, b) => b[1] - a[1] || a[0].name.localeCompare(b[0].name));
  const box_ = el('select', { 'aria-label': `The app's rule for: ${r.text.slice(0, 60)}`, 'data-keep': `scr:house-tie:${r.id}`,
    onChange: () => save((all) => all.map((x) => (x.id === r.id ? { ...x, rule: box_.value } : x))) },
  el('option', { value: '' }, 'Only a reminder'), list.map(([rule]) => el('option', { value: rule.id }, rule.name)));
  return [box_];
}

export function houseBox(S) {
  const rules = houseOf(S.campaign);
  const save = (make) => S.save((c) => { c.screen = { ...(c.screen || {}), house: make(houseOf(c)) }; });
  const shown = S.run ? rules.filter((r) => r.on !== false) : rules;
  return box('House rules', shown.length ? shown.map((r) => (S.run ? el('p', { class: 'scr-said' }, r.text) : el('div', { class: 'desk-row' }, el('label', { class: 'talk-tick grow' },
    el('input', { type: 'checkbox', checked: r.on !== false, 'data-keep': `scr:house:${r.id}`, onChange: (e) => { const on = e.target.checked; save((all) => all.map((x) => (x.id === r.id ? { ...x, on } : x))); } }), el('span', {}, r.text)),
  ...(ruleOf(S, r, save) || []),
  btn('Remove', () => save((all) => all.filter((x) => x.id !== r.id)), { name: `Remove the rule: ${r.text.slice(0, 60)}` })))) : fine('None written here.'),
  S.run ? null : el('div', { class: 'scr-pair' }, line('house', 'Another', typed.rule, (v) => { typed.rule = v; }, { hint: 'A flask may be drunk as a Bonus Action' }),
    btn('Add the rule', async () => {
      const text = typed.rule.trim();
      if (!text) { toast('Write the rule first', 'warn'); return; }
      const id = newId('hr');
      // This field is emptied at once and no other: what stands in the forms around it is not sent yet.
      typed.rule = '';
      giveBack('scr:house', '');
      if (!await save((all) => [...all.filter((x) => x.id !== id), { id, text, on: true }])) { typed.rule = text; giveBack('scr:house', text); }
    }, { kind: 'small', keep: 'scr:house:add' })), S.run ? null : fine('A reminder for you. The app does not count by what is written here. Where it has a rule for it, choose that one, and it is switched on there.'),
    appRules());
}

/* ------------------------------------------------------------------ */
/* what comes                                                          */
/* ------------------------------------------------------------------ */

export function comingBox(S) {
  const clocks = (S.campaign.clocks || []).filter((c) => !isFull(c));
  const daily = clocks.filter((c) => c.advanceOnDay);
  const today = Number(S.campaign.day) || 1;
  const rows = [...daily.map((c) => ({ day: today + (c.size - c.filled), text: `${c.label} is full` })),
    ...clocks.filter((c) => Number.isInteger(c.dueDay) && c.dueDay > today).map((c) => ({ day: c.dueDay, text: `${c.label} strikes` })),
    ...eventsOf(S.campaign).filter((p) => p.day > today).map((p) => ({ day: p.day, text: lineOf(p) }))].sort((a, b) => a.day - b.day).slice(0, 8);
  const slow = clocks.filter((c) => !c.advanceOnDay && !Number.isInteger(c.dueDay) && strikesOf(c).length);
  return box('If nobody stops it', rows.length ? el('ol', { class: 'scr-coming' }, rows.map((r) => el('li', {}, el('span', { class: 'num' }, r.day === today + 1 ? 'Tomorrow' : `In ${r.day - today} days`), ' ', named(r.text))))
    : fine('Nothing is on its way. A counter that moves each day, or a day you plan for in the calendar, stands here.'),
  slow.length ? fine(`Waiting for your hand: ${slow.map((c) => c.label).join(', ')}.`) : null);
}

/* ------------------------------------------------------------------ */
/* getting it ready                                                    */
/* ------------------------------------------------------------------ */

/** Keep the app's line for each gap of these scenes that is open and has no draft. */
export async function fillWith(S, scenes) {
  let n = 0;
  let waiting = 0;
  await S.act(async () => {
    for (const page of scenes) {
      const waits = new Set(S.draftsOf(page).map((d) => d.id));
      const open = openGaps(page);
      const gaps = open.filter((g) => !waits.has(g.id));
      waiting += open.length - gaps.length;
      // One after the other: each is a save of its own page.
      // eslint-disable-next-line no-await-in-loop
      if (gaps.length) { await S.write(page, (now) => gaps.reduce((p, g) => keepLine(p, { ...g, text: offerFor(g, { level: S.level }), by: 'app' }), now)); n += gaps.length; }
    }
  });
  toast(n ? `${n} line${n === 1 ? '' : 's'} filled in. Change what does not fit.` : waiting ? 'What is open has a draft. Read it, and keep it or throw it away.' : 'Nothing was open', n ? 'ok' : 'info');
}

/** Put what a model answered for these gaps on their page, to wait there. How many could be used: one that sets a number of its own is thrown away. */
export async function layDrafts(S, page, gaps, text, made) {
  const { drafts, opens } = readDraft(text, gaps);
  const known = numbersOf(page, S.level);
  const good = drafts.filter((d) => !oddNumber(d.text, known));
  // Its tab is an offer too: it is taken only where the DM chose none.
  if (good.length) await S.write(page, (now) => { const next = putDrafts(now, good, made); return opens && !isTab(next.run?.opens) ? { ...next, draftOpens: opens } : next; });
  return good.length;
}

/** Ask the model for the open gaps of these scenes, a few at a time. What it writes waits for the DM. */
function draftWith(S, scenes) {
  const jobs = scenes.map((page) => ({ page, gaps: openGaps(page).filter((g) => !S.draftsOf(page).some((d) => d.id === g.id)) }))
    .flatMap((x) => Array.from({ length: Math.ceil(x.gaps.length / DRAFT_MOST) }, (_, i) => ({ page: x.page, gaps: x.gaps.slice(i * DRAFT_MOST, (i + 1) * DRAFT_MOST) })))
    .map(({ page, gaps }) => {
      const ask = draftAsk(page, gaps, { level: S.level, about: S.root?.name || S.campaign?.name || '', form: true });
      return { ask: { system: ask.system, prompt: ask.prompt, form: 'scene' }, goes: along(S.campaign, FILL, { not: wordsOf(page) }), sends: `All that stands in ${page.name || 'the scene'}, and what is open in it`, from: named(page.name || 'the scene'), use: (text, made) => layDrafts(S, page, ask.gaps, text, made) };
    });
  if (!jobs.length) { toast('Nothing is open that has no draft', 'info'); return; }
  writeAll(jobs, S.redraw, 1000);
}

/** The other tabs show the scene that is on the stage, so what waits at another place is not there yet. */
const onStage = (S) => (S.scene.id === S.onStage ? '' : ', once this place is on the stage');

function readyBox(S) {
  if (!S.scene) return null;
  const chapter = S.chapter;
  const n = readiness(chapter.scenes);
  const here = S.gaps.length;
  const now = writingNow();
  const ideas = ideasOf(S.scene);
  return box('Getting ready', el('div', { class: 'scr-tiles' }, statTile('From the book', n.book, 'in this chapter'), statTile('Yours', n.dm, 'lines'), statTile('Filled in', n.app + n.ai, 'by the app or a model'), statTile('Open', n.open, n.waiting ? `${n.waiting} with a draft` : 'to fill')),
    fine('First comes what the book says. The app has a line for each thing it leaves open, and a model can write better ones. Nothing of either is on the screen while you play until you keep it.'),
    el('div', { class: 'btnrow' }, btn(here ? `Fill this scene (${here})` : 'This scene is full', () => fillWith(S, [S.scene]), { kind: 'small', off: !here, keep: 'scr:fill:scene' }),
      btn('Fill the whole chapter', () => fillWith(S, chapter.scenes), { off: !n.open, keep: 'scr:fill:chapter' })),
    lotStrip('scr:long:stop'),
    now ? el('div', { class: 'strip', role: 'status' }, el('span', { class: 'grow' }, `The model writes: ${now.done} of ${now.of}`), btn('Stop', () => { now.stop = true; toast('It stops after this one'); }))
      : canWrite() || S.canFill ? el('div', {}, el('div', { class: 'btnrow' }, btn(`Draft this scene with the model${priceWords(FILL)}`, () => draftWith(S, [S.scene]), { off: !here, keep: 'scr:draft:scene' }), btn('Draft the chapter', () => S.long('chapter', { scenes: chapter.scenes, name: (chapter.top || S.scene).name }), { off: !n.open, keep: 'scr:draft:chapter' }),
        S.scenes.length > 1 && S.scenes.includes(S.scene) ? btn('Read the book for holes', () => S.long('holes'), { keep: 'scr:draft:holes' }) : null),
        goesOut(whoDoes(FILL)) ? fine(`The scene goes to ${dealName(whoDoes(FILL))}${along(S.campaign, FILL, { not: wordsOf(S.scene) }).leaves}. The chapter says first what it costs.`) : null,
        fold('new-things', 'Something new for this scene', el('div', { class: 'btnrow' }, Object.entries(THINGS).map(([kind, name]) => btn(`Draft a ${name}`, () => inventOne(S, kind), { keep: `scr:new:${kind}` })))),
        ideas.length ? fine(`Waiting for you: ${ideas.map((x) => x.name).join(', ')}. Monsters are on Combat, items and maps on Out of combat${onStage(S)}.`) : null)
        : el('div', {}, staysHere() ? fine('You chose this computer\'s model on the helper\'s card, so nothing here goes to a service.') : null, fine('No model runs on this computer. With one, it can draft what is open. The pages of a book go to no other computer, unless you turn that on in Settings, under Helpers.'),
          fine('A key works too, for what needs no page: Anthropic, OpenAI or OpenRouter invents monsters, items and maps from your few words, OpenRouter, OpenAI or Retro Diffusion draws them, and ElevenLabs makes a sound.'),
          el('div', { class: 'btnrow' }, btn('Keys and services', () => goTo('settings/keys')))),
    lastTrouble() ? el('div', { class: 'strip is-trouble', role: 'alert' }, lastTrouble()) : null,
    el('div', { class: 'scr-pair' }, pick('opens', 'This scene opens on', [['', `As the scene is: ${TABS[S.opensBy]}`], ...['combat', 'out', 'talk', 'main'].map((t) => [t, TABS[t]])], isTab(S.scene.run?.opens) ? S.scene.run.opens : '', (v) => S.page((now) => setOpens(now, v)))),
    isTab(S.scene.draftOpens) && !isTab(S.scene.run?.opens) && S.scene.draftOpens !== S.opensBy ? el('p', { class: 'fine' }, `The model would open it on ${TABS[S.scene.draftOpens]}. `, btn('Do that', () => S.page((now) => setOpens(now, now.draftOpens)))) : null,
    S.scene.run?.skip?.length ? el('p', { class: 'fine' }, `${S.scene.run.skip.length} left out here. `, btn('Ask me again', () => S.page(unskipAll))) : null);
}

/* ------------------------------------------------------------------ */
/* the chapters                                                        */
/* ------------------------------------------------------------------ */

const KIND = { fight: 'Fight', road: 'Road', talk: 'Talk', explore: 'Look around' };

const MANY = 12;
/** A long list by its part around the one that is open. What is before and after it is folded. */
function around(key, list, at, draw) {
  const from = Math.max(0, Math.min(Math.max(at, 0) - MANY / 2, list.length - MANY));
  const [before, after] = [list.slice(0, from), list.slice(from + MANY)];
  return [before.length ? fold(`${key}:before`, `${before.length} before these`, draw(before)) : null, draw(list.slice(from, from + MANY)),
    after.length ? fold(`${key}:after`, `${after.length} after these`, draw(after)) : null].flat().filter(Boolean);
}

/** The chapters: a press goes down to the place. What is on the stage is changed by its own button there. */
function chaptersBox(S) {
  if (!S.scenes.length) return null;
  const roots = adventuresIn(S.pages);
  const own = S.pages.some((p) => ['lore', 'place'].includes(p.kind) && !p.adventure && !p._error);
  const tops = [...new Set(S.scenes.map((p) => chapterOf(S.scenes, p.id)))];
  const inside = (top) => S.scenes.filter((p) => chapterOf(S.scenes, p.id) === top);
  const row = (p) => el('li', { style: `--in:${Math.min(Math.max((p.depth || 1) - 1, 0), 5)}` }, el('button', { type: 'button', class: 'book-link', 'aria-current': p.id === S.scene?.id ? 'true' : null, onClick: () => goHeight('place', p.id) }, p.name || 'No name'),
    ' ', el('span', { class: 'muted fine' }, [KIND[sceneOf(p).kind], p.id === S.onStage && 'on the stage', !S.run && openGaps(p).length && `${openGaps(p).length} open`, !S.run && noticedWaits(p).length && `${noticedWaits(p).length} to read`].filter(Boolean).join(', ')));
  const rows = (list) => el('ul', { class: 'scr-chapters' }, list.map(row));
  const chapter = (top) => {
    const mine = inside(top);
    return mine.length === 1 ? rows(mine) : fold(`chapter:${top.id}`, `${top.name} (${mine.length})`, around(`chapter:${top.id}`, mine, mine.indexOf(S.scene), rows), mine.includes(S.scene));
  };
  return box('Chapters', roots.length + own > 1 ? pick('root', 'The adventure', [...roots.map((r) => [r.id, r.name]), ...(own ? [['own', 'My own pages']] : [])], S.root?.id || 'own', (v) => S.pickRoot(v)) : null,
    ...around('chapters', tops, tops.indexOf(S.chapter.top), (list) => list.map(chapter)));
}

/* ------------------------------------------------------------------ */
/* a place                                                             */
/* ------------------------------------------------------------------ */

function placeHead(S, desk) {
  const page = S.scene;
  const on = page.id === S.onStage;
  const region = regionOf(S.campaign, page, S.scenes);
  const top = S.chapter.top;
  const regions = regionsOf(S.campaign);
  // A page of another adventure takes that one with it. One that is an adventure itself has no scene to play.
  const played = S.scenes.includes(page);
  const its = page.within ? S.pages.find((p) => p.id === page.within) : null;
  const whole = !played && page.adventure && !page.within;
  return box(page.name || 'No name', el('p', { class: 'muted fine' }, [KIND[sceneOf(page).kind], top && top !== page && `in ${top.name || 'No name'}`, region && !page.regionId && `in ${region.name}, as its chapter is`].filter(Boolean).join(', ')),
    el('div', { class: 'btnrow' }, on ? el('span', { class: 'chip accent' }, 'On the stage') : btn('Put it on the stage', () => S.pickScene(page.id), { kind: 'small', keep: 'place:stage', off: whole }),
      bookLink('pages', page.id, 'Open it in the World book')),
    played ? null : fine(whole ? 'This page is a whole adventure. Put one of its scenes on the stage.'
      : `It is not in the adventure that is open. ${its ? its.name || 'The adventure it is in' : 'Your own pages'} will open with it when you put it on the stage.`),
    regions.length ? el('div', { class: 'region-set' }, pick(`region:${page.id}`, 'It lies in', [['', top && top !== page ? 'The region of its chapter' : 'No region yet'], ...regions.map((r) => [r.id, r.name || 'No name'])], page.regionId || '',
      (id) => S.page((now) => ({ ...now, regionId: id || null })))) : null);
}

/** The maps that lead here, and the first of them as a picture to press. */
function mapsBox(S, desk) {
  const into = desk.pinsTo(S.scene.id);
  const made = ideasOf(S.scene).some((x) => x.kind === 'map') || thingsOf(S.scene, 'map').length;
  const own = desk.mapOf?.(S.scene.mapId);
  if (!into.length && !made && !own) return null;
  return box('Its map', own ? el('div', { class: 'desk-row', 'data-own-map': own.id }, el('span', { class: 'grow' }, own.name || 'A map'), btn('Open the map', () => openOnDeck(own.id), { keep: 'place:map', name: `Open the map of ${S.scene.name || 'this place'}` })) : null, into.slice(0, 5).map(({ map, pin }) => el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, `${pin.label || 'A pin'} on ${map.name || 'the map'}`), btn('Show it on the map', () => openOnDeck(map.id, pin.id), { name: `Show ${pin.label || 'the pin'} on ${map.name || 'the map'}` }))),
    made ? el('p', { class: 'fine' }, `The map of the scene is on Out of combat${onStage(S)}.`) : null);
}

export function placeTab(S, desk) {
  if (!S.scene) return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, noScene(S)));
  const secrets = S.pages.filter((p) => (p.adventure && /\b(?:secrets?|the truth|background|behind the scenes)\b/i.test(p.name || '') && p.within === S.root?.id));
  const here = S.found.people.map((id) => S.people.find((p) => p.id === id)).filter(Boolean);
  const mine = peopleOf(null, [S.scene], S.people);
  const people = [...new Set([...here, ...mine])];
  const others = S.people.filter((p) => !people.includes(p));
  const of = (q) => q.placeId === S.scene.id;
  const parts = partsOf(S.scene);
  // On a large screen the words of the scene stand in the column of what is read.
  const book = isRead(S.scene.id) ? null : box('What the book says', parts.length ? keepsPlace(`says:${S.scene.id}`, el('div', { class: 'scr-text' }, parts.flatMap((p) => (p.as === 'read' ? [el('div', { class: 'scr-aloud' }, ...bookProse(p.text, S.scene, S.pages))] : bookProse(p.text, S.scene, S.pages))))) : fine('No text on this page.'),
    S.scene.bookPage ? fine(`Page ${S.scene.bookPage} of the book`) : null);
  const its = box('Its people', people.length ? people.slice(0, 8).map((p) => personRow(S, p)) : fine('Nobody is named here.'),
    others.length ? fold('place-others', `Everybody else (${others.length})`, [...others.slice(0, MANY).map((p) => personRow(S, p)), others.length > MANY ? fine(`And ${others.length - MANY} more in the World book.`) : null]) : null);
  const quests = openQuests(S.campaign, of) ? stageQuests(S.campaign, of) : null;
  const counts = S.run ? countsBox(S) : null;
  const only = secrets.length ? box('What only you know', secrets.slice(0, MANY).map((p) => el('p', { class: 'scr-said' }, bookLink('pages', p.id, p.name || 'No name')))) : null;
  if (fits(S)) {
    return work('place', { about: S.scene?.id, left: [placeHead(S, desk), book], right: [its, counts, quests, mapsBox(S, desk)], folds: [
      tuck('chapters', 'Chapters', S.chapter.top ? `${S.chapter.top.name || 'No name'}, and every other scene` : 'Every scene of the adventure', chaptersBox(S)),
      only && tuck('secrets', 'What only you know', listed(secrets.map((p) => p.name || 'No name'), 2), only)] });
  }
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, placeHead(S, desk), S.run ? null : readyBox(S), book),
    el('div', { class: 'cockpit-rail' }, its, counts, mapsBox(S, desk), quests, chaptersBox(S), only));
}
