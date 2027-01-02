/**
 * THE DM'S ONE SCREEN: six tabs that hold an evening, whatever the campaign.
 *
 *   Main            how it stands, in numbers, and the rules at a glance
 *   Combat          the fight, and what turns it
 *   Out of combat   the scene: read aloud, checks, traps, what if, the road
 *   Talk            the talk, and the people of the scene
 *   Campaign        the world, a region, a place (heights.js and deck.js)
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
 * screen-main.js, screen-scene.js and deck.js. Campaign draws itself, inside
 * this frame: its maps and its charts are not made again for every roll.
 */

import { captureFields, el, getState, inTurn, keeping, keepsPlace, restoreFields, sendTyped, setState, toast, watch } from '../../core/store.js';
import { go as openPlace } from '../../app.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign, castOf, changeCampaign, isAway, listCampaigns, readAway, toPlay } from '../../core/campaign.js';
import { derive } from '../../core/derive.js';
import { allPages, changePage, keepPages, pagesOf } from '../../core/pages.js';
import { heightPath } from '../../core/heights.js';
import { goHeight, heightNow } from './heights.js';
import { TABS, chapterOf, draftsOf, isTab, openGaps, opensOn, scenesIn, sceneOf, sceneWith, screenOf } from '../../core/screen.js';
import { recover, hearFight, hearTable, followHeroes, onFightMoved, publish, state as fight } from './runner.js';
import { loadSheet } from '../../ui/kit.js';
import { mapIdle } from '../../ui/map.js';
import { refreshFeeds } from '../../ui/components/liveside.js';
import { hearElsewhere, sendNotice } from './stage.js';
import { readQuests } from './quests.js';
import { readPrep } from './tonight.js';
import { dueStrip, readEvents } from './days.js';
import { readPacks } from './realm-here.js';
import { lookAtReady } from './reveal.js';
import { onStage, readTalks } from './social.js';
import { dayTurned } from './strikes.js';
import { DM_CUSTOM, dmData, makeCtx, takeWanted } from './shared.js';
import { btn, forgetWriting } from './screen-parts.js';
import { combatTab, fightHands, foesWaiting, mainTab } from './screen-main.js';
import { noScene, outTab, talkTab } from './screen-scene.js';
import { fillWith } from './screen-campaign.js';
import { FILL, lookForModel, whoDoes, writingNow } from './screen-model.js';
import { again, helperDrafts, openLong } from './helper.js';
import { forgetThing } from './screen-things.js';
import { foesOf } from '../../core/scene-things.js';
import { deskSide, toolsFor } from './side.js';
import * as keys from './desk-keys.js';
import * as rowMenu from './row-menu.js';
import * as columns from './columns.js';
import { comesBack, fits, leaves, onKind } from './desk-fit.js';
import { deskRead, reads, tellRead } from './desk-read.js';
import { tellNames } from './pointing.js';
import { mapRoomStands } from './map-room.js';
import { readSuggested } from './suggested.js';
import { endedPanel } from '../lobby/close.js';
import { awayNotice, finishedNotice } from './wind-down.js';
import { partyTab } from './herodesk.js';
import { heldNotice, pauseRow } from './pause.js';
import { partyNow, partyIs } from '../../core/party.js';
import { afterFight, joinedNotice, openScenes, sceneSwitch } from './scene-list.js';
import * as life from '../../ui/life-row.js';
import { keepVoice } from './voice.js';
import { forgetShelf, listenForBooks, lookThrough, openWork } from './bring-in.js';

export const title = 'Screen';
const NAME = 'dm-screen';

let container = null;
let unsubscribe = null;
let campaign = null;
let everybody = [];
// Nothing is saved in a campaign that is put away, so which of its scenes is read is known here alone: { id, screen }.
let looked = null;
// A scene that was picked is open at once, while it is being saved: what is made next belongs to it, not to the one before.
let picked = null;
const standsIn = () => (isAway(campaign) && looked?.id === campaign.id ? looked.screen : { ...screenOf(campaign), ...(picked && picked.id === campaign?.id ? picked.change : null) });
let campaigns = [];
const kept = keepPages();
const turn = inTurn();
const EMPTY = sceneOf({ id: '', parts: [] });

// Which tab is this device's, as Set up or Run is: two screens of one DM may differ.
const KEY = 'toonanvil.dmscreen';
const mine = { tab: 'main', ...(() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } })() };
const remember = () => { try { localStorage.setItem(KEY, JSON.stringify(mine)); } catch { /* the next visit starts on Main */ } };

const left = () => !container || container.dataset.rendered !== NAME;

// The six tabs are the six places of the rail, so the address says which is open.
// Another window of the DM's may change a rule: the chances on Main and what a hit does go by it.
watch('tableRules', () => { if (!left()) drawSoon(); });
watch('ruleCounts', () => { if (!left()) drawSoon(); });
watch('part', ({ part }) => { if (left() || !isTab(part) || part === mine.tab) return; mine.tab = part; remember(); draw(); });
// Another height of Campaign, by its buttons, a link or the browser's Back.
watch('deep', ({ deep, part }) => { if (!left() && mine.tab === 'campaign' && part === 'campaign' && nest?.deck?.standsAt() !== deep) draw({ news: true }); });

export async function render(root) {
  if (shown) before = [shown, container];
  container = root;
  const feed = live.fromHere();
  nest = null;
  const { part } = getState();
  if (isTab(part)) { mine.tab = part; remember(); } else setState({ part: mine.tab });
  const here = () => root === container && !left();
  let drawn = false;
  const want = takeWanted(NAME);
  forgetShelf();
  const cast = db.list('npcs').catch(() => []);
  const styles = Promise.all(['./screen.css', './desk-fit.css'].map((f) => loadSheet(new URL(f, import.meta.url).href).catch(() => {})));
  shown = null;
  const pages = allPages();
  const around = Promise.all([readQuests(true, pages), readPrep(true), readEvents(true, pages), readPacks()]).catch(() => {});
  [campaign] = await Promise.all([oneThatIsOn(), dmData(), recover(() => { if (drawn && here()) draw(); }), kept.read(null, pages).catch(() => {}), styles, around]);
  await hearTable();
  everybody = await cast;
  readTalks(campaign, everybody);
  // Main is another board with each step, so the step is known before it is drawn.
  await life.known({ campaign, pages: kept.all() });
  if (!here()) return;
  drawn = true;
  desk.pages = pages;       // Campaign, when it is what opens, asks for them no second time
  draw();
  desk.pages = null;
  // Whatever Campaign was opened for is found on it, so it is not drawn before it is there.
  await nest?.coming;
  if (!here()) return;
  if (want?.book) lookThrough(stand(), want.book);
  lookAtReady(pages);
  readSuggested().then((other) => { if (other && !left()) draw(); });
  lookForModel(() => { if (!left()) draw(); });
  soundOut();

  hearElsewhere(container);
  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['table', 'characters', 'campaigns', 'events', 'encounters', 'homebrew', 'npcs', 'scenes', 'pages', ...DM_CUSTOM], hear);
}

async function oneThatIsOn() {
  campaigns = await listCampaigns();
  // Put away in another window, the one that is open here stays open, to be read.
  if (campaign && !isAway(campaign) && isAway(campaigns.find((c) => c.id === campaign.id))) readAway(campaign.id);
  return activeCampaign(campaigns);
}

/** All of it again, after something came in out of a book: our own saves come over no wire. */
async function reread() {
  const all = await Promise.all([oneThatIsOn(), kept.read().catch(() => {}), dmData(), db.list('npcs').catch(() => everybody)]);
  [campaign, , , everybody] = all;
  await life.known({ campaign, pages: kept.all() });
  if (!left()) draw();
  soundOut();
}

/** How the campaign's book is written, once: for a campaign from before the app knew that, and for one that has a book now. */
async function soundOut() {
  if (isAway(campaign)) return;          // nothing is saved in it
  const saved = await keepVoice(campaign, { pages: kept.all(), people: everybody });
  if (saved && saved.id === campaign?.id) adopt(saved);
}

async function hear(news) {
  if (left()) { unsubscribe?.(); unsubscribe = null; return; }
  // A roll is one line in one panel, unless it is an initiative the fight waits for.
  if (live.onlyEvents(news)) {
    if (onStage()) readTalks(campaign);          // a feature used in the talk is such a line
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
  if (of('campaigns', 'table', 'pages')) soundOut();
  await drawSoon();
}

/** Not under the hand of a DM who is moving something on the map. */
async function drawSoon() { await mapIdle(); if (!left()) draw({ news: true }); }

keys.listen(() => (left() ? null : container), (tab) => go(tab));
rowMenu.listen(() => (left() ? null : container), () => draw());
onKind(() => { if (!left()) draw(); });          // another kind of window has other columns
onFightMoved(() => { if (!left()) draw(); });
life.onMove(() => { if (!left() && mine.tab === 'main') drawSoon(); });
listenForBooks(() => (left() ? null : stand()));

/* ------------------------------------------------------------------ */
/* the screen as it stands                                             */
/* ------------------------------------------------------------------ */

const older = (saved) => saved.id === campaign?.id && String(saved.updatedAt || '') < String(campaign.updatedAt || '');
/** What was just saved. Other news may have come while it was: an older copy never takes the place of a newer one. */
const adopt = (saved) => { if (saved && !older(saved)) campaign = saved; if (!left()) draw(); };

/** One thing at a time, the same press once. False when it was not saved, and it says so. */
async function act(work, key = null) {
  const doing = turn(work, key);
  if (!doing) return false;
  try { await doing; return true; } catch (err) { toast(err.message || String(err), 'bad'); return false; } finally { if (!left()) draw(); }
}

/** Which scene, or which adventure, is open. */
async function openAs(change) {
  if (!isAway(campaign)) {
    const to = picked = campaign ? { id: campaign.id, change: { ...(picked?.id === campaign.id ? picked.change : {}), ...change } } : null;
    if (to) draw();
    try { return await save((c) => { c.screen = { ...(c.screen || {}), ...change }; }); } finally {
      if (picked === to) { picked = null; if (to && !left()) draw(); }        // not saved: it goes back
    }
  }
  looked = { id: campaign.id, screen: { ...standsIn(), ...change } };
  draw();
  return true;
}

/** Change the campaign as it is saved now. The change may run twice, so it works from what it is given. */
const save = async (change) => {
  if (!campaign) { toast('There is no campaign yet. One begins on Main, or on Campaign.', 'warn'); return false; }
  try { adopt(await changeCampaign(campaign, change)); return true; } catch (err) { toast(err.message || String(err), 'bad'); return false; }
};
const write = async (page, change) => kept.put(await changePage(kept.get(page.id) || page, change));

/** `at`: as if this page were on the stage. That is how Campaign shows a place. */
function stand(at = null) {
  const ctx = makeCtx({ redraw: draw });
  const pages = campaign ? pagesOf(kept.all(), campaign) : [];
  const { root: opened, scene: on } = standsIn();
  const { root, scenes } = scenesIn(pages, opened);
  const chosen = on ? sceneWith(scenes, on) : null;
  const scene = (at && (sceneWith(scenes, at) || pages.find((p) => p.id === at))) || chosen || scenes[0] || null;
  const everyone = (getState().characters || []).map((ch) => Object.assign(derive(ch, ctx.sources()), { name: ch.name || 'Unnamed', classId: ch.classes?.[0]?.class || null }));   // a copy would lose checkFor()
  partyIs(campaign);
  // The party (core/party.js), and whoever stands in the fight that is on.
  const ours = new Set(partyNow(getState().characters, campaign).map((h) => h.id));
  if (fight.started) for (const c of fight.combatants) if (c.characterId) ours.add(c.characterId);
  const heroes = everyone.filter((d) => ours.has(d.id));
  const read = scene ? sceneOf(scene) : EMPTY;
  // Monsters the DM added stand with the book's.
  const found = { ...read, foes: scene ? foesOf(scene, read) : [] };
  const top = scene ? chapterOf(scenes, scene.id) : null;
  return { ctx, campaign, pages, onStage: chosen?.id || null, all: toPlay(campaigns), now: () => campaign, reread, toBoard, root, scenes, scene, heroes, everyone, found, run: getState().run,
    level: heroes.length ? Math.round(heroes.reduce((n, d) => n + d.level, 0) / heroes.length) : 1,
    people: castOf(everybody.filter((p) => !p._error), campaign),
    gaps: scene ? openGaps(scene, read) : [], drafts: scene ? draftsOf(scene) : [], draftsOf,
    opensBy: scene ? opensOn({ ...scene, run: null }, read) : 'main',
    tab: mine.tab, fresh: () => stand(),
    chapter: { top, scenes: top ? scenes.filter((p) => chapterOf(scenes, p.id) === top) : scene ? [scene] : [] },
    redraw: (how) => { if (!left()) draw(how); }, go, act, save, adopt, write, put: (page) => { kept.put(page); if (!left()) draw(); },
    // A draft on the page asks for another one of itself.
    again, writing: Boolean(writingNow()), canFill: Boolean(whoDoes(FILL)),
    // A long work, from a button on a board: the helper's card says first what it costs.
    long: openLong, can: (job) => Boolean(whoDoes(job)),
    page: (change) => act(() => write(scene, change), `page:${scene.id}`),
    dayTurned: (struck) => act(() => dayTurned(campaign, struck, adopt)),
    pickScene, pickRoot: (id) => openAs({ root: id, scene: null }) };
}

/** Main, at one of its boards. */
function toBoard(id) {
  life.see(id);
  go('main');
}

/** Which board Main is now, or null for the evening itself. */
function boardOf(S) {
  if (mine.tab !== 'main') return null;
  const at = life.board();
  if (!life.chosen() && ['bring-in', 'get-ready'].includes(at) && openWork(S)) return 'bring-in';
  if (campaign && ['wind-down', 'put-away'].includes(at)) return at;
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
  const { onStage, scene: stood } = stand();
  const was = stood?.id;            // the first one, when none was ever chosen
  // A page that is not of the open adventure: the one it is of opens with it, or else it would be no scene at all.
  const { scenes } = scenesIn(pagesOf(kept.all(), campaign), standsIn().root);
  const inside = sceneWith(scenes, id);
  if (inside && inside.id !== id) { await pickScene(inside.id); return; }
  const root = inside ? {} : { root: page.within || 'own' };
  // It opens now, and so does what goes along with it. The save comes later, when the DM may be somewhere else.
  const saved = openAs({ ...root, scene: id });
  // Campaign was at the place of the last one, so it goes along.
  // So it does when Campaign was opened before the very first choice was saved: it began at the world.
  const deep = getState().deep;
  if (mine.tab === 'campaign' && ((was !== id && deep === heightPath({ h: 'place', id: was })) || (!onStage && deep === 'world'))) goHeight('place', id);
  // While it runs, a scene opens on the tab it is played on. A fight that is on stays in sight.
  if (getState().run && !fight.started) go(opensOn(inside || page));
  await saved;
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

/** `fresh`: a field that was sent is empty again. Campaign empties its own, and keeps the others. `news`: nobody pressed anything, so Campaign is drawn only for what it shows. */
function draw({ fresh = false, news = false } = {}) {
  if (left()) return;
  if (mine.tab === 'campaign' && nest?.host.isConnected) paint({ news });
  else if (fresh) paint(); else keeping(container, paint);
}

/* ---- Campaign, which draws itself ---- */

let nest = null;      // { host, coming }: where deck.js draws, kept while this screen is open

const same = (saved) => saved && campaign?.id === saved.id && String(saved.updatedAt || '') === String(campaign.updatedAt || '');
let later = 0;
/** What deck.js gets of this screen. */
const desk = { stand, reread,
  // Changed there: the row at the top and the side say it too, when what is done now is done.
  took: (saved) => {
    if (same(saved) || older(saved)) return;
    campaign = saved;
    cancelAnimationFrame(later);
    later = requestAnimationFrame(() => { if (!left() && mine.tab === 'campaign') draw({ news: true }); });
  } };

function openCampaign() {
  const host = nest?.host || el('div', { class: 'heights-host', 'aria-busy': 'true' });
  host.dataset.rendered = 'dm-deck';
  const read = desk.pages;
  const coming = import('./deck.js').then(async (deck) => { const went = await deck.render(host, desk, read); if (nest?.host === host) nest.deck = deck; host.removeAttribute('aria-busy'); return went; })
    .catch((err) => { console.error('[screen] Campaign did not open', err); host.replaceChildren(el('p', { class: 'muted' }, 'This did not open. Check the connection and press Campaign again.')); });
  nest = { host, coming, deck: nest?.deck || null };
  return host;
}
/** It is left: what is typed there is sent, and it hears no news until it is opened again. */
function shutCampaign() {
  if (!nest?.host.dataset.rendered) return;
  sendTyped(nest.host);
  delete nest.host.dataset.rendered;
}

/** Put `next` where `was` is, with what is typed and open in it. */
function change(was, next) {
  const kept = captureFields(was);
  const { scrollTop } = was;
  was.replaceWith(next);
  restoreFields(next, kept);
  next.scrollTop = scrollTop;
}

let shown = null;     // the tab that is drawn
let before = null;    // [tab, container] of the last visit, until this one is drawn

function paint({ news = false } = {}) {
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
  tellNames(S);
  tellRead(S);
  mapRoomStands(S);
  const fit = fits(S);
  const at = mine.tab === 'campaign';
  if (at) S.height = heightNow(campaign, S);
  const notices = el('div', { class: 'desk-notices' }, ...[awayNotice(S), finishedNotice(S), heldNotice(S), afterFight(S), joinedNotice(S), mine.tab === 'main' ? endedPanel(campaign, draw) : null, sendNotice(), campaign && !isAway(campaign) ? dueStrip(() => ({ campaign, keep: adopt })) : null,
    helperDrafts(S, mine.tab), !S.scene && campaign && mine.tab === 'main' && !S.board ? noScene(S) : null].filter(Boolean));
  const side = deskSide(S, mine.tab, tools);
  const read = reads(S) ? deskRead(S, mine.tab, keys.allKeys()) : null;
  if (before) leaves(...before); else if (shown && shown !== mine.tab) leaves(shown, container);
  before = null;
  if (at && nest?.host.isConnected) {
    change(container.querySelector(':scope > .scr-bar'), sceneBar(S));
    change(container.querySelector('.desk-notices'), notices);
    change(container.querySelector('.desk > .desk-side'), side);
    // The third column comes and goes with the width of the window.
    const was = container.querySelector('.desk > .desk-read');
    if (was && read) change(was, read);
    else if (read) container.querySelector('.desk-middle').after(columns.handle('read'), read);
    else if (was) { was.previousElementSibling.remove(); was.remove(); }
    if (nest.deck) nest.deck.heard(campaign, { all: !news });
  } else {
    if (!at) shutCampaign();
    const body = el('div', { class: 'scr-body', role: 'region', 'aria-label': TABS[mine.tab] }, at ? openCampaign() : { main: mainTab, combat: combatTab, out: outTab, talk: talkTab, party: partyTab }[mine.tab](S));
    container.replaceChildren(sceneBar(S), el('div', { class: 'desk' }, keepsPlace(`desk-middle:${mine.tab}`, el('div', { class: 'desk-middle' }, notices, body)),
      read ? [columns.handle('read'), read] : null, columns.handle('side'), side));
  }
  container.classList.toggle('is-fit', fit);
  container.querySelector('.desk').classList.toggle('has-read', Boolean(read));
  columns.fit(container);
  if (shown !== mine.tab) {
    const tab = shown = mine.tab;
    comesBack(tab, container);
    // Campaign is read first, so what was open on it is there a moment later. Opened for a map or a book, it stands at that.
    if (at) nest.coming.then((went) => { if (!went && !left() && mine.tab === tab) comesBack(tab, container); });
  }
  keys.mark(container);
  rowMenu.heard();
  publish();
}

function sceneBar(S) {
  const at = S.scenes.indexOf(S.scene);
  const step = (n, words) => btn(words, () => pickScene(S.scenes[at + n].id), { off: !S.scenes[at + n], name: `${words} scene`, keep: `scr:step:${n}` });
  return el('div', { class: 'scr-bar' },
    S.run && S.scene ? sceneSwitch(S) : el('p', { class: `scr-stands${S.run ? ' is-run' : ''}`, role: 'status' }, el('strong', {}, S.run ? 'Running. ' : 'Setting up. '),
      !S.scene ? (S.run ? 'There is no scene to run yet.' : 'A scene comes first.') : S.gaps.length ? `${S.gaps.length} still open in this scene.` : 'Nothing is open in this scene.'),
    S.scenes.length ? el('div', { class: 'scr-scene' }, step(-1, 'Before'), el('select', { 'aria-label': 'The scene', 'data-keep': 'scr:scene', onChange: (e) => pickScene(e.target.value) },
      S.scenes.map((p) => el('option', { value: p.id, selected: p === S.scene || null }, `${'\u2003'.repeat(Math.min(Math.max((p.depth || 1) - 1, 0), 3))}${p.name || 'No name'}`))), step(1, 'Next'), S.scenes.length > 1 ? btn('All', () => openScenes(S), { name: 'All the scenes', keep: 'scr:scenes' }) : null) : null,
    S.chapter.top && S.chapter.top !== S.scene ? el('span', { class: 'muted fine' }, S.chapter.top.name) : null, pauseRow(S), columns.foldButton());
}
