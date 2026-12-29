/**
 * THE DM'S ONE SCREEN: five tabs that hold an evening, whatever the campaign.
 *
 *   Main            how it stands, in numbers, and the rules at a glance
 *   Combat          the fight, and what turns it
 *   Out of combat   the scene: read aloud, checks, traps, what if, the road
 *   Talk            the talk, and the people of the scene
 *   Campaign        chapters, counters, factions, house rules, what comes
 *
 * It has two ways to stand, and the switch is beside the title at the top
 * (app.js). "Set up" shows what the book leaves open, with something to fill
 * it. "Run" shows what is there and nothing that was not kept, and a scene
 * opens on the tab it is played on. Main begins with what is left to do in the
 * one, and with the scene that is played in the other.
 *
 * Nothing here is a second copy: the fight is runner.js, the talk social.js, a
 * day or a clock core/strikes.js, a box read aloud core/adventure.js. What this
 * screen saves of its own is said at the top of core/screen.js.
 *
 * This file has the data, the saves and the frame. The tabs are in
 * screen-main.js, screen-scene.js and screen-campaign.js.
 */

import { el, getState, inTurn, keeping, setState, toast, watch } from '../../core/store.js';
import { go as openPlace } from '../../app.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign, castOf, changeCampaign, listCampaigns } from '../../core/campaign.js';
import { derive } from '../../core/derive.js';
import { allPages, changePage, keepPages, pagesOf } from '../../core/pages.js';
import { TABS, chapterOf, draftsOf, isTab, openGaps, opensOn, scenesIn, sceneOf, screenOf } from '../../core/screen.js';
import { recover, hearFight, hearTable, followHeroes, onFightMoved, publish, state as fight } from './runner.js';
import { loadSheet } from '../../ui/kit.js';
import { mapIdle } from '../../ui/map.js';
import { refreshFeeds } from '../../ui/components/liveside.js';
import { hearElsewhere, sendNotice } from './stage.js';
import { readQuests } from './quests.js';
import { readPrep } from './tonight.js';
import { dueStrip, readEvents } from './days.js';
import { lookAtReady } from './reveal.js';
import { readTalks } from './social.js';
import { dayTurned } from './strikes.js';
import { DM_CUSTOM, dmData, makeCtx, takeWanted } from './shared.js';
import { btn, forgetWriting } from './screen-parts.js';
import { combatTab, fightHands, foesWaiting, mainTab } from './screen-main.js';
import { noScene, outTab, talkTab } from './screen-scene.js';
import { campaignTab, fillWith } from './screen-campaign.js';
import { canWrite, lookForModel, writingNow } from './screen-model.js';
import { again, helperDrafts } from './helper.js';
import { forgetThing } from './screen-things.js';
import { thingsOf } from '../../core/scene-things.js';
import { deskSide, toolsFor } from './side.js';
import * as keys from './desk-keys.js';
import * as rowMenu from './row-menu.js';
import { readSuggested } from './suggested.js';
import { endedPanel } from '../lobby/close.js';
import * as life from '../../ui/life-row.js';
import { forgetShelf, listenForBooks, lookThrough, openWork } from './bring-in.js';

export const title = 'Screen';
const NAME = 'dm-screen';

let container = null;
let unsubscribe = null;
let campaign = null;
let everybody = [];
let campaigns = [];
const kept = keepPages();
const turn = inTurn();
const EMPTY = sceneOf({ id: '', parts: [] });

// Which tab is this device's, as Set up or Run is: two screens of one DM may differ.
const KEY = 'toonanvil.dmscreen';
const mine = { tab: 'main', ...(() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } })() };
const remember = () => { try { localStorage.setItem(KEY, JSON.stringify(mine)); } catch { /* the next visit starts on Main */ } };

const left = () => !container || container.dataset.rendered !== NAME;

// The five tabs are the five places of the rail, so the address says which is open.
// Another window of the DM's may change a rule: the chances on Main and what a hit does go by it.
watch('tableRules', () => { if (!left()) drawSoon(); });
watch('part', ({ part }) => { if (left() || !isTab(part) || part === mine.tab) return; mine.tab = part; remember(); draw(); });

export async function render(root) {
  container = root;
  const { part } = getState();
  if (isTab(part)) { mine.tab = part; remember(); } else setState({ part: mine.tab });
  const here = () => root === container && !left();
  let drawn = false;
  const want = takeWanted(NAME);
  forgetShelf();
  const cast = db.list('npcs').catch(() => []);
  const styles = loadSheet(new URL('./screen.css', import.meta.url).href).catch(() => {});
  const pages = allPages();
  const around = Promise.all([readQuests(true, pages), readPrep(true), readEvents(true, pages)]).catch(() => {});
  [campaign] = await Promise.all([oneThatIsOn(), dmData(), recover(() => { if (drawn && here()) draw(); }), kept.read(null, pages).catch(() => {}), styles, around]);
  await hearTable();
  everybody = await cast;
  readTalks(campaign, everybody);
  // Main is another board with each step, so the step is known before it is drawn.
  await life.known({ campaign, pages: kept.all() });
  if (!here()) return;
  drawn = true;
  draw();
  if (want?.book) lookThrough(stand(), want.book);
  lookAtReady();
  readSuggested().then((other) => { if (other && !left()) draw(); });
  lookForModel(() => { if (!left()) draw(); });

  hearElsewhere(container);
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['table', 'characters', 'campaigns', 'events', 'encounters', 'homebrew', 'npcs', 'scenes', 'pages', ...DM_CUSTOM], hear);
}

async function oneThatIsOn() {
  campaigns = await listCampaigns();
  return activeCampaign(campaigns);
}

/** All of it again, after something came in out of a book: our own saves come over no wire. */
async function reread() {
  const all = await Promise.all([oneThatIsOn(), kept.read().catch(() => {}), dmData(), db.list('npcs').catch(() => everybody)]);
  [campaign, , , everybody] = all;
  await life.known({ campaign, pages: kept.all() });
  if (!left()) draw();
}

async function hear(news) {
  if (left()) { unsubscribe?.(); unsubscribe = null; return; }
  // A roll is one line in one panel, unless it is an initiative the fight waits for.
  if (live.onlyEvents(news)) {
    if (await hearTable()) await drawSoon(); else if (!left()) refreshFeeds(container);
    return;
  }
  const of = (...kinds) => news.gap || news.changes.some((c) => kinds.includes(c.kind));
  // What a phone says into a talk comes as `pages` with no id. The talk's panel draws itself.
  const talk = (c) => c.kind === 'scenes' || (c.kind === 'pages' && !c.id);
  if (news.changes.some(talk)) {
    readTalks(campaign);
    // So does what a player suggests, and it waits at the side.
    if (await readSuggested() && !left()) await drawSoon();
  }
  if (!news.gap && news.changes.length && news.changes.every(talk)) return;
  if (of('characters')) setState({ characters: await db.list('characters') });
  if (of('table')) await session.refresh().catch(() => {});
  if (of('homebrew')) setState({ homebrew: await db.list('homebrew') });
  if (of(...DM_CUSTOM)) await dmData();
  if (of('encounters')) await hearFight();
  if (of('events')) await hearTable();
  if (of('pages')) await kept.read(news).catch(() => {});
  if (of('campaigns', 'table')) {
    campaign = await oneThatIsOn();
    await life.known({ campaign, pages: kept.all() });
  }
  if (of('npcs')) { everybody = await db.list('npcs').catch(() => everybody); readTalks(campaign, everybody); }
  await drawSoon();
}

/** Not under the hand of a DM who is moving something on the map. */
async function drawSoon() { await mapIdle(); if (!left()) draw(); }

keys.listen(() => (left() ? null : container), (tab) => go(tab));
rowMenu.listen(() => (left() ? null : container));
onFightMoved(() => { if (!left()) draw(); });
life.onMove(() => { if (!left() && mine.tab === 'main') drawSoon(); });
listenForBooks(() => (left() ? null : stand()));

/* ------------------------------------------------------------------ */
/* the screen as it stands                                             */
/* ------------------------------------------------------------------ */

const adopt = (saved) => { if (saved) campaign = saved; if (!left()) draw(); };

/** One thing at a time, the same press once. False when it was not saved, and it says so. */
async function act(work, key = null) {
  const doing = turn(work, key);
  if (!doing) return false;
  try { await doing; return true; } catch (err) { toast(err.message || String(err), 'bad'); return false; } finally { if (!left()) draw(); }
}

/** Change the campaign as it is saved now. The change may run twice, so it works from what it is given. */
const save = async (change) => {
  if (!campaign) { toast('There is no campaign yet. The Deck is where one begins.', 'warn'); return false; }
  try { adopt(await changeCampaign(campaign, change)); return true; } catch (err) { toast(err.message || String(err), 'bad'); return false; }
};
const write = async (page, change) => kept.put(await changePage(kept.get(page.id) || page, change));

function stand() {
  const ctx = makeCtx({ redraw: draw });
  const pages = campaign ? pagesOf(kept.all(), campaign) : [];
  const at = screenOf(campaign);
  const { root, scenes } = scenesIn(pages, at.root);
  const scene = scenes.find((p) => p.id === at.scene) || scenes[0] || null;
  const heroes = (getState().characters || []).map((ch) => ({ ...derive(ch, ctx.sources()), name: ch.name || 'Unnamed' }));
  const read = scene ? sceneOf(scene) : EMPTY;
  // Monsters the DM added stand with the book's.
  const found = { ...read, foes: [...read.foes, ...thingsOf(scene, 'foe').filter((x) => x.record).map((x) => ({ id: x.record, count: 1 }))] };
  const top = scene ? chapterOf(scenes, scene.id) : null;
  return { ctx, campaign, pages, all: campaigns, now: () => campaign, reread, toBoard, root, scenes, scene, heroes, found, run: getState().run,
    level: heroes.length ? Math.round(heroes.reduce((n, d) => n + d.level, 0) / heroes.length) : 1,
    people: castOf(everybody.filter((p) => !p._error), campaign),
    gaps: scene ? openGaps(scene, read) : [], drafts: scene ? draftsOf(scene) : [], draftsOf,
    opensBy: scene ? opensOn({ ...scene, run: null }, read) : 'main',
    chapter: { top, scenes: top ? scenes.filter((p) => chapterOf(scenes, p.id) === top) : [] },
    redraw: (how) => { if (!left()) draw(how); }, go, act, save, adopt, write, put: (page) => { kept.put(page); if (!left()) draw(); },
    // A draft on the page asks for another one of itself.
    again, writing: Boolean(writingNow()), canFill: canWrite(),
    page: (change) => act(() => write(scene, change), `page:${scene.id}`),
    dayTurned: (struck) => act(() => dayTurned(campaign, struck, adopt)),
    pickScene, pickRoot: (id) => save((c) => { c.screen = { ...(c.screen || {}), root: id, scene: null }; }) };
}

/** Main, at one of its two boards. */
function toBoard(id) {
  life.see(id);
  go('main');
}

/** Which board Main is now, or null for the evening itself. */
function boardOf(S) {
  if (mine.tab !== 'main') return null;
  const at = life.board();
  if (!life.chosen() && ['bring-in', 'get-ready'].includes(at) && openWork(S)) return 'bring-in';
  // Run is for playing, also before the first session. The DM can still press the step.
  return at === 'bring-in' || (at === 'get-ready' && (life.chosen() || !S.run)) ? at : null;
}

function go(tab) {
  mine.tab = isTab(tab) ? tab : 'main';
  remember();
  openPlace(`${NAME}/${mine.tab}`);
  draw();
}

async function pickScene(id) {
  const page = kept.get(id);
  if (!page) return;
  forgetWriting();
  forgetThing();
  if (!await save((c) => { c.screen = { ...(c.screen || {}), scene: id }; })) return;
  // While it runs, a scene opens on the tab it is played on. A fight that is on stays in sight.
  if (getState().run && !fight.started) go(opensOn(page));
}

watch('run', () => {
  if (left()) return;
  forgetWriting();
  forgetThing();
  draw();
});

/* ------------------------------------------------------------------ */
/* drawing                                                             */
/* ------------------------------------------------------------------ */

/** `fresh`: a field that was sent is empty again. */
function draw({ fresh = false } = {}) {
  if (left()) return;
  if (fresh) paint(); else keeping(container, paint);
}

function paint() {
  const { sources, monsters } = makeCtx({ redraw: draw });
  followHeroes(getState().characters || [], sources(), monsters);
  const S = stand();
  // What is still to be filled in, on the rail's own buttons.
  const open = (tab) => S.gaps.filter((g) => g.tab === tab).length;
  const marks = S.run ? {} : Object.fromEntries(Object.keys(TABS).filter(open).map((id) => [id, { n: open(id), words: `${open(id)} open` }]));
  if (JSON.stringify(marks) !== JSON.stringify(getState().marks || {})) setState({ marks });
  const tools = toolsFor(S, save);
  S.prepared = tools.prepared;
  // The row at the top says what is next by what stands here, and which board Main is.
  life.tell({ campaign, pages: kept.all(), scene: S.scene?.id, foes: foesWaiting(S).length, hands: { ...fightHands(S), scene: pickScene, book: (book) => lookThrough(S, book),
    fill: async (id) => {
      if (id !== S.scene?.id) await pickScene(id);
      await fillWith(stand(), [kept.get(id)].filter(Boolean));
    } } });
  S.board = boardOf(S);
  const body = el('div', { class: 'scr-body', role: 'region', 'aria-label': TABS[mine.tab] },
    { main: mainTab, combat: combatTab, out: outTab, talk: talkTab, campaign: campaignTab }[mine.tab](S));
  const middle = el('div', { class: 'desk-middle' }, ...[mine.tab === 'main' ? endedPanel(campaign, draw) : null, sendNotice(), campaign ? dueStrip(() => ({ campaign, keep: adopt })) : null,
    helperDrafts(S, mine.tab), !S.scene && campaign && mine.tab === 'main' && !S.board ? noScene(S) : null, body].filter(Boolean));
  container.replaceChildren(sceneBar(S), el('div', { class: 'desk' }, middle, deskSide(S, mine.tab, tools)));
  keys.mark(container);
  publish();
}

function sceneBar(S) {
  const at = S.scenes.indexOf(S.scene);
  const step = (n, words) => btn(words, () => pickScene(S.scenes[at + n].id), { off: !S.scenes[at + n], name: `${words} scene`, keep: `scr:step:${n}` });
  return el('div', { class: 'scr-bar' },
    el('p', { class: `scr-stands${S.run ? ' is-run' : ''}`, role: 'status' }, el('strong', {}, S.run ? 'Running. ' : 'Setting up. '),
      !S.scene ? (S.run ? 'There is no scene to run yet.' : 'A scene comes first.') : S.run ? 'Only what you kept is here.' : S.gaps.length ? `${S.gaps.length} still open in this scene.` : 'Nothing is open in this scene.'),
    S.scenes.length ? el('div', { class: 'scr-scene' }, step(-1, 'Before'), el('select', { 'aria-label': 'The scene', 'data-keep': 'scr:scene', onChange: (e) => pickScene(e.target.value) },
      S.scenes.map((p) => el('option', { value: p.id, selected: p === S.scene || null }, `${'\u2003'.repeat(Math.min(Math.max((p.depth || 1) - 1, 0), 3))}${p.name || 'No name'}`))), step(1, 'Next')) : null,
    S.chapter.top && S.chapter.top !== S.scene ? el('span', { class: 'muted fine' }, S.chapter.top.name) : null);
}
