/**
 * WHAT GOES ON HERE: what the DM kept of the world that moves (core/moves.js),
 * where the heroes are. It stands beside every tab of the Screen and on the page
 * of a region, with what can be done with it at the table: say its rumour to
 * every phone at once, and lay on the heroes what it does to them.
 *
 * Nothing happens before it is pressed. Players are sent the words of a rumour
 * and never whether it is true, and an effect with its own name.
 */

import { el, plainLinks, toast } from '../../core/store.js';
import { changeCampaign, currentRegion } from '../../core/campaign.js';
import { logAfter } from '../../core/events.js';
import { newAct } from '../../core/hand.js';
import { longHash } from '../../core/pages.js';
import { newsIn, newsOf } from '../../core/moves.js';
import { linkedIn } from '../../ui/links.js';
import { deckDay } from './days.js';
import { people } from './ruletables.js';
import { layOwn } from './runner.js';
import { btn, fine, fold } from './screen-parts.js';

const MOST = 5;
const who = new Map();          // a line -> whom it is for; '' is every hero
const given = new Map();        // a line -> who has it, by this screen
const asks = new Map();         // a line and a hero -> the act, the same when it is pressed again
let busy = false;

async function once(work, redraw) {
  if (busy) return;
  busy = true;
  try { await work(); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; }
  redraw();
}

/** Say it to every player. The line of the Story has one id, so two screens say it once. */
async function tell(campaign, item, keep) {
  const heard = await logAfter('rumour_heard', { what: plainLinks(item.rumour.text), threadKey: `rumour:${item.id}` },
    { id: `mv-${longHash([campaign.id, campaign.moves.seed, item.id].join('\n'))}`, campaignId: campaign.id, characterId: null });
  if (!heard) return;
  keep(await changeCampaign(campaign, (c) => { const now = newsOf(c).find((x) => x.id === item.id); if (now) now.told = Number(c.day) || 1; }));
  toast('Every player hears it now', 'ok');
}

async function give(item, targets) {
  const { name, says = '', rules = [], harm, time } = item.lay;
  const has = given.get(item.id) || new Set();
  given.set(item.id, has);
  for (const p of targets) {
    if (has.has(p.name)) continue;
    const key = `${item.id}|${p.value}`;
    if (!asks.has(key)) asks.set(key, { act: newAct(), own: { name, says, rules, ...(harm ? { harm: true } : {}) }, time });
    // One after the other: each is a save of its own, and what was given stands if one fails.
    // eslint-disable-next-line no-await-in-loop
    await layOwn({ hero: p.hero }, asks.get(key));
    has.add(p.name);
  }
  toast(`${name}: ${targets.map((p) => p.name).join(', ')}`, 'ok');
}

/** The buttons of one line. `keep(saved)` takes the campaign as it was saved. */
function pressRow(campaign, item, { keep, redraw }) {
  const heroes = people().filter((p) => p.hero);
  const has = given.get(item.id) || new Set();
  const left = heroes.filter((p) => !has.has(p.name));
  const chosen = left.find((p) => p.value === who.get(item.id));
  const { lay } = item;
  return el('div', { class: 'btnrow' },
    item.told ? el('span', { class: 'muted fine' }, 'The players heard it') : btn('Tell the players', () => once(() => tell(campaign, item, keep), redraw),
      { kind: 'small', keep: `news:tell:${item.id}`, name: `Tell the players: ${plainLinks(item.rumour.text)}` }),
    lay && left.length ? [left.length > 1 ? el('label', { class: 'table-who' }, el('span', {}, `"${lay.name}" for`),
      el('select', { 'data-keep': `news:who:${item.id}`, onChange: (e) => { who.set(item.id, e.target.value); redraw(); } },
        el('option', { value: '' }, 'Every hero'), left.map((p) => el('option', { value: p.value, selected: p === chosen || null }, p.name)))) : null,
    btn(`Give ${chosen || left.length === 1 ? (chosen || left[0]).name : 'them'} "${lay.name}"`, () => once(() => give(item, chosen ? [chosen] : left), redraw),
      { kind: 'small', keep: `news:give:${item.id}` })] : null,
    lay && has.size ? el('span', { class: 'muted fine', role: 'status' }, `${[...has].join(', ')}: ${lay.name}`) : null);
}

/** The lines of a region, newest first, or none. `here`: the party is in it. */
export function newsLines(campaign, regionId, { keep, redraw }) {
  const here = (currentRegion(campaign)?.id || null) === (regionId || null);
  return newsIn(campaign, regionId).slice(0, MOST).map((x) => el('div', { class: 'news-line', 'data-news': x.id },
    el('p', {}, el('span', { class: 'timeline-when' }, `${deckDay(campaign, x.day, true)} `), linkedIn(el('span', {}), String(x.line || ''))),
    x.rumour?.text ? el('p', { class: 'fine' }, el('strong', {}, `People say (${x.rumour.true ? 'true' : 'not true'}): `), linkedIn(el('span', {}), x.rumour.text)) : null,
    x.hook ? el('p', { class: 'fine' }, el('strong', {}, 'For the heroes: '), x.hook) : null,
    x.lay?.says ? el('p', { class: 'fine' }, el('strong', {}, `${x.lay.name}: `), x.lay.says) : null,
    // It happens to whoever is there.
    here && x.rumour?.text ? pressRow(campaign, x, { keep, redraw }) : null));
}

/** Beside every tab, while something goes on where the heroes are. */
export function newsFold(S) {
  const region = currentRegion(S.campaign);
  const lines = S.campaign ? newsLines(S.campaign, region?.id || null, { keep: S.adopt, redraw: S.redraw }) : [];
  return lines.length ? fold('news', `What goes on here (${lines.length})`, [region ? fine(region.name || 'No name') : null, ...lines], true) : null;
}
