/**
 * Stage as a top-level mode - the live now.
 *
 * Owns the reload-mid-fight recovery (pull/adopt): the runner's state is
 * module-scratch, and a DM who reloads during round three deserves round
 * three back. Redraws on table/character changes; the fight itself is this
 * browser's local truth published outward, so no encounters subscription -
 * re-adopting remote state would fight the DM's own in-flight edits.
 *
 * Also carries the active campaign down to the strip: Stage is the landing
 * screen, and "there is no campaign yet" is the one piece of Deck state a
 * DM must not have to go looking for.
 */

import { el, keeping, setState, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { activeCampaign, changeCampaign, castOf } from '../../core/campaign.js';
import { keepPages, moveLore } from '../../core/pages.js';
import { recover, hearFight, hearTable, startFight, turn } from './runner.js';
import { mapIdle } from '../../ui/map.js';
import { refreshFeeds } from '../../ui/components/liveside.js';
import * as stage from './stage.js';
import { readQuests } from './quests.js';
import { readPrep } from './tonight.js';
import { readEvents } from './days.js';
import { readPacks } from './realm-here.js';
import { lookAtReady } from './reveal.js';
import { onStage, readTalks } from './social.js';
import { DM_CUSTOM, dmData, makeCtx } from './shared.js';
import * as life from '../../ui/life-row.js';

export const title = 'Stage';

let container = null;
let unsubscribe = null;
let campaign = null;
let npcs = [];
const kept = keepPages();   // the pages, only for the row at the top
let pagesRead = false;
/** What the row does with the fight, here where it stands. */
const inHand = {
  fight: async () => { await startFight(); draw(); },
  // The step is on the screen at once. What it ended on a hero is saved after it.
  turn: async () => { const step = turn(1); draw(); await step; draw(); },
};
/** The row says what is next by these. Before the pages are here it would say that there is no scene. */
const tellRow = () => { if (pagesRead && container.dataset.rendered === 'dm-stage') life.tell({ campaign, pages: kept.all(), stage: inHand }); };
let lateQuests = false;   // they came after the first draw, so they stand last in the rail
const AROUND_MS = 150;    // what a small world needs, and nobody sees

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  const here = () => root === container && container.dataset.rendered === 'dm-stage';
  // What stands around the fight. A large world is slow to read, and a fight
  // does not wait for it: the Stage is drawn without what is not here by then.
  let whole = false;
  const around = Promise.all([readQuests(true), readPrep(true), readEvents(true), readPacks()]).then(() => { whole = true; });
  const cast = db.list('npcs').catch(() => []);
  lateQuests = false;
  let drawn = false;
  // Together: none of these needs the answer of another.
  [campaign] = await Promise.all([activeCampaign(), dmData(), recover(() => { if (drawn && here()) draw(); })]);
  await hearTable();          // the players' rolls, and what they say into the fight
  // The campaign's NPCs, so the DM can save a voice to one from the Stage -
  // the first DM-side use of the npcs kind. Best-effort: an offline solo
  // Stage still runs.
  const everybody = await cast;
  npcs = castOf(everybody, campaign);
  readTalks(campaign, everybody);     // its panel draws itself when they are in
  await Promise.race([around, new Promise((done) => { setTimeout(done, AROUND_MS); })]);
  drawn = true;
  draw();
  // All of the pages, which can be many: asked for only when the fight stands.
  const told = () => { pagesRead = true; tellRow(); };
  kept.read().then(told, told);      // the row waits for this, and not for ever
  lookAtReady();
  if (!whole) {
    lateQuests = true;
    around.then(() => { if (here()) stage.arrived(); });
  }
  // Lore from before there were pages. The World book says so if it cannot.
  const before = campaign;
  if (campaign?.lore?.length) {
    moveLore(campaign).then((now) => { if (campaign === before) campaign = now; }, () => {});
  }

  stage.hearElsewhere(container);
  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['table', 'characters', 'campaigns', 'events', 'encounters',
    'homebrew', 'npcs', 'scenes', 'pages', ...DM_CUSTOM],
    async (news) => {
    // The question is whether Stage is still the mode on this root. Painting
    // into a view another mode owns is how a player's sheet grew grant
    // buttons once.
    const left = () => container.dataset.rendered !== 'dm-stage';
    if (left()) {
      unsubscribe?.(); unsubscribe = null; return;
    }
    // A roll is one line in one panel. It used to rebuild the whole Stage,
    // which emptied the monster search and put the board back to zoom 1.
    // Unless it is a player's initiative for the fight being set up.
    if (live.onlyEvents(news)) {
      if (onStage()) readTalks(campaign);        // a feature used in the talk is such a line
      if (await hearTable() && !left()) { await mapIdle(); if (!left()) draw(); }
      else if (!left()) refreshFeeds(container);
      return;
    }
    if (news.gap || news.changes.some((c) => c.kind === 'pages')) kept.read(news).then(tellRow, () => {});
    // A talk, or what a phone says into one, which comes as `pages` with no id:
    // the panel of the talk alone. Pages are saved every few seconds while
    // somebody writes in one, and nothing else here shows them.
    if (!news.gap && news.changes.length && news.changes.every((c) => ['scenes', 'pages', 'events'].includes(c.kind))) {
      if (news.changes.some((c) => c.kind === 'scenes' || (c.kind === 'pages' && !c.id))) readTalks(campaign);
      if (news.changes.some((c) => c.kind === 'events')) {
        if (await hearTable() && !left()) { await mapIdle(); if (!left()) draw(); } else if (!left()) refreshFeeds(container);
      }
      return;
    }
    if (news.gap || news.changes.some((c) => c.kind === 'characters')) {
      setState({ characters: await db.list('characters') });
    }
    // The strip lists who is seated. The shell refreshes this too, but not
    // necessarily before this screen draws.
    if (news.gap || news.changes.some((c) => c.kind === 'table')) {
      await session.refresh().catch(() => {});
    }
    if (news.gap || news.changes.some((c) => c.kind === 'homebrew')) {
      setState({ homebrew: await db.list('homebrew') });
    }
    if (news.gap || news.changes.some((c) => DM_CUSTOM.includes(c.kind))) await dmData();
    if (news.gap || news.changes.some((c) => c.kind === 'encounters')) await hearFight();
    if (news.gap || news.changes.some((c) => c.kind === 'events')) await hearTable();
    campaign = await activeCampaign();
    const all = await db.list('npcs').catch(() => null);
    npcs = castOf(all || [], campaign);
    readTalks(campaign, all);
    await mapIdle();
    if (!left()) draw();
  });
}

function draw() { keeping(container, paint); }

function paint() {
  container.innerHTML = '';
  const box = el('div', {});
  container.append(box);
  stage.render(box, makeCtx({ redraw: draw }), campaign, {
    npcs,
    onDrawn: tellRow,      // also when the Stage draws only itself, as it does for each step of the fight
    lateQuests,
    // Saved already, by the reminders at the top.
    onSaved: (saved) => { campaign = saved; draw(); },
    // Voices and prepared fights are kept on the campaign. True when saved.
    onCampaign: async (change) => {
      try { campaign = await changeCampaign(campaign, change); } catch (err) {
        toast(err.message, 'bad');
        return false;
      }
      draw();
      return true;
    },
  });
}
