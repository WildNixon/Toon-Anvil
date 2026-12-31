/**
 * WHAT GOES ON HERE: what the DM kept of the world that moves (core/moves.js),
 * where the heroes are. It stands beside every tab of the Screen and on the page
 * of a region, with what can be done with it at the table: say its rumour to
 * every phone at once, and lay on the heroes what it does to them.
 *
 * Nothing happens before it is pressed. Players are sent the words of a rumour
 * and never whether it is true, and an effect with its own name.
 *
 * Where the table plays with diseases, a sickness of the world is one of them:
 * it has steps and a save that comes due, and stands under "Afflictions". Which
 * one it is, is kept on the line (`sick`): '' is the one night it was before.
 */

import { el, getState, plainLinks, toast } from '../../core/store.js';
import { changeCampaign, currentRegion } from '../../core/campaign.js';
import { logAfter } from '../../core/events.js';
import { newAct } from '../../core/hand.js';
import { longHash } from '../../core/pages.js';
import { newsIn, newsOf } from '../../core/moves.js';
import { SICKNESS, SICKNESS_IS } from '../../core/moves-words.js';
import { catches, hasIt, sicknesses } from './afflictions.js';
import { deckDay } from './days.js';
import { people } from './ruletables.js';
import { layOwn } from './runner.js';
import { btn, fine, fold } from './screen-parts.js';
import { named } from './shared.js';

const MOST = 5;
const who = new Map();          // a line -> whom it is for; '' is every hero
const given = new Map();        // a line -> who has it, by this screen
const asks = new Map();         // a line and a hero -> the act, the same when it is pressed again
let busy = false;
let next = null;                // what was chosen in a list while a press was being saved

async function once(work, redraw) {
  if (busy) return;
  busy = true;
  try { await work(); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; }
  const then = next;
  next = null;
  if (then) then(); else redraw();
}
/** A second press is no second gift, but a choice in a list is what the person sees there: it waits, and the last one counts. */
const choose = (work, redraw) => { if (busy) next = () => once(work, redraw); else once(work, redraw); };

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

/** What a sickness of the world can be at this table, and which one this line is. Null: it is no sickness, or the rule is off. */
function sickOf(campaign, item, redraw) {
  const all = item.lay?.name === SICKNESS ? sicknesses(campaign, redraw) : [];
  if (!all.length) return null;
  const one = item.sick === '' ? null : all.find((t) => t.id === item.sick) || all.find((t) => t.id === SICKNESS_IS) || all[0];
  return { all, one };
}
const chooseSick = async (campaign, item, sick, keep) => keep(await changeCampaign(campaign, (c) => { const now = newsOf(c).find((x) => x.id === item.id); if (now) now.sick = sick; }));

async function infect(campaign, thing, targets) {
  const got = [];
  for (const p of targets) {
    const hero = getState().characters.find((c) => c.id === p.hero);
    // eslint-disable-next-line no-await-in-loop
    if (hero && await catches(campaign, thing, hero)) got.push(p.name);
  }
  if (got.length) toast(`${thing.name}: ${got.join(', ')}. It stands under "Afflictions".`, 'ok');
}

/** The buttons of one line. `keep(saved)` takes the campaign as it was saved. */
function pressRow(campaign, item, { keep, redraw }) {
  const heroes = people().filter((p) => p.hero);
  const sick = sickOf(campaign, item, redraw);
  const ill = sick?.one;
  const has = ill ? new Set(heroes.filter((p) => hasIt(campaign, ill, p.hero)).map((p) => p.name)) : given.get(item.id) || new Set();
  const left = heroes.filter((p) => !has.has(p.name));
  const chosen = left.find((p) => p.value === who.get(item.id));
  const lay = ill || item.lay;
  return el('div', { class: 'btnrow' },
    item.told ? el('span', { class: 'muted fine' }, 'The players heard it') : btn('Tell the players', () => once(() => tell(campaign, item, keep), redraw),
      { kind: 'small', keep: `news:tell:${item.id}`, name: `Tell the players: ${plainLinks(item.rumour.text)}` }),
    sick ? el('label', { class: 'table-who' }, el('span', {}, 'What is it?'),
      el('select', { 'data-keep': `news:sick:${item.id}`, onChange: (e) => { const sick = e.target.value; choose(() => chooseSick(campaign, item, sick, keep), redraw); } },
        sick.all.map((t) => el('option', { value: t.id, selected: t === ill || null }, t.name)),
        el('option', { value: '', selected: !ill || null }, `${SICKNESS}, until they have rested`))) : null,
    lay && left.length ? [left.length > 1 ? el('label', { class: 'table-who' }, el('span', {}, `"${lay.name}" for`),
      el('select', { 'data-keep': `news:who:${item.id}`, onChange: (e) => { who.set(item.id, e.target.value); redraw(); } },
        el('option', { value: '' }, 'Every hero'), left.map((p) => el('option', { value: p.value, selected: p === chosen || null }, p.name)))) : null,
    btn(`Give ${chosen || left.length === 1 ? (chosen || left[0]).name : 'them'} "${lay.name}"`, () => once(() => (ill ? infect(campaign, ill, chosen ? [chosen] : left) : give(item, chosen ? [chosen] : left)), redraw),
      { kind: 'small', keep: `news:give:${item.id}` })] : null,
    lay && has.size ? el('span', { class: 'muted fine', role: 'status' }, `${[...has].join(', ')}: ${lay.name}`) : null);
}

const laySays = (lay) => (lay?.says ? el('p', { class: 'fine' }, el('strong', {}, `${lay.name}: `), lay.says) : null);

/** The lines of a region, newest first, or none. `here`: the party is in it. */
export function newsLines(campaign, regionId, { keep, redraw }) {
  const here = (currentRegion(campaign)?.id || null) === (regionId || null);
  return newsIn(campaign, regionId).slice(0, MOST).map((x) => el('div', { class: 'news-line', 'data-news': x.id },
    el('p', {}, el('span', { class: 'timeline-when' }, `${deckDay(campaign, x.day, true)} `), named(String(x.line || ''))),
    x.rumour?.text ? el('p', { class: 'fine' }, el('strong', {}, `People say (${x.rumour.true ? 'true' : 'not true'}): `), named(String(x.rumour.text))) : null,
    x.hook ? el('p', { class: 'fine' }, el('strong', {}, 'For the heroes: '), x.hook) : null,
    laySays(sickOf(campaign, x, redraw)?.one || x.lay),
    // It happens to whoever is there.
    here && x.rumour?.text ? pressRow(campaign, x, { keep, redraw }) : null));
}

/** Beside every tab, while something goes on where the heroes are. */
export function newsFold(S) {
  const region = currentRegion(S.campaign);
  const lines = S.campaign ? newsLines(S.campaign, region?.id || null, { keep: S.adopt, redraw: S.redraw }) : [];
  return lines.length ? fold('news', `What goes on here (${lines.length})`, [region ? fine(region.name || 'No name') : null, ...lines], true) : null;
}
