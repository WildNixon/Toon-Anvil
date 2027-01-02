/**
 * FROM ITS HISTORY: what the DM kept of a region's past (core/history-use.js), on
 * the region's own page, with what can be done with a line tonight. It becomes a
 * quest or a rumour, and where it could change a price or a tie it offers to.
 *
 * Nothing happens before it is pressed. Why a thing came about stands here for the
 * DM, and no player is sent it. Before the players hear a line that is only for
 * the DM, or that names somebody they do not know, it asks (sureToShow in days.js).
 */

import { el, plainLinks, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { didOf, doOffer, offersIn, offerWords, pastOf, questIdOf, questOf, toldOf, undoOffer, yearWords } from '../../core/history-use.js';
import { changePage, longHash } from '../../core/pages.js';
import { lineOf } from '../../core/timeline.js';
import { dayPanel, eventsOf, keepEvent, once, sureToShow } from './days.js';
import { questsOf, readQuests, repaintQuests } from './quests.js';
import { btn, fine, fold } from './screen-parts.js';
import { bookLink, named } from './shared.js';

const MOST = 4;

/** Say it to every player. The line of the Story has one id, so two screens say it once. */
async function tell(campaign, page) {
  const what = toldOf(page);
  const heard = await logAfter('rumour_heard', { what, threadKey: `rumour:${page.id}` },
    { id: `hl-${longHash([campaign.id, page.id].join('\n'))}`, campaignId: campaign.id, characterId: null });
  if (!heard) return;
  keepEvent(await changePage(page, (now) => ({ ...now, fromHistory: { ...now.fromHistory, told: Number(campaign.day) || 1 } })));
  toast('Every player hears it now', 'ok');
}

/** A row for one thing a kept line has changed, with its Undo. `keep(saved)` takes the campaign as it was saved. */
export const didRow = (campaign, d, keep) => el('div', { class: 'btnrow', 'data-did': d.id }, el('span', { class: 'fine', role: 'status' }, `${offerWords(campaign, d.e, true)}.`),
  btn('Undo', () => once(`history:${d.id}`, async () => keep(await undoOffer(campaign, d.id)), 'It is as it was'), { keep: `history:undo:${d.id}`, name: `Undo: ${offerWords(campaign, d.e, true)}` }));

function row(campaign, page, keep, regionId) {
  const text = plainLinks(lineOf(page));
  const why = (Array.isArray(page.fromHistory.why) ? page.fromHistory.why : []).filter((w) => w !== 'by chance' && !text.includes(w));
  const quest = questsOf(campaign).find((q) => q.id === questIdOf(campaign, page));
  return el('div', { class: 'news-line', 'data-past': page.id },
    el('p', {}, el('span', { class: 'timeline-when' }, `${yearWords(page)} `), named(lineOf(page))),
    why.length ? el('p', { class: 'muted fine' }, `Because: ${why.join(', ')}.`) : null,
    el('div', { class: 'btnrow' },
      quest ? bookLink('pages', quest.id, 'Its quest') : btn('Make a quest of it', () => once(`history:quest:${page.id}`, async () => {
        const made = await questOf(campaign, page, regionId);
        await readQuests(true);
        repaintQuests();
        toast(`"${made.name}" is a quest now, hidden from players`, 'ok');
      }), { keep: `history:quest:${page.id}`, name: `Make a quest of it: ${text.slice(0, 60)}` }),
      page.fromHistory.told ? el('span', { class: 'muted fine' }, 'The players heard it')
        : !toldOf(page) ? el('span', { class: 'muted fine' }, 'All of it is only for you')
        : btn('Tell it as a rumour', () => sureToShow(page, campaign, 'Tell this to the players?') && once(`history:tell:${page.id}`, () => tell(campaign, page)),
          { keep: `history:tell:${page.id}`, name: `Tell it as a rumour: ${text.slice(0, 60)}` }),
      offersIn(page, campaign).map((o) => btn(`${offerWords(campaign, o.e, false)}?`, () => once(`history:${o.id}`, async () => keep(await doOffer(campaign, page, o))), { keep: `history:do:${o.id}` }))),
    didOf(campaign).filter((d) => d.page === page.id).map((d) => didRow(campaign, d, keep)));
}

/** The box, or null while nothing of it was kept. `desk()` is { campaign, keep }. */
export function pastBox(desk, regionId) {
  const linesNow = () => { const { campaign } = desk(); return campaign ? pastOf(campaign, eventsOf(campaign), regionId) : []; };
  if (!linesNow().length) return null;
  return el('section', { class: 'panel rivets scr-box', 'aria-label': 'From its history' }, el('span', { class: 'lvl' }, 'From its history'), dayPanel(() => {
    const { campaign, keep } = desk();
    const rows = linesNow().map((p) => row(campaign, p, keep, regionId));
    return rows.length ? [fine('What you kept of it on the Story. Only you see this.'), ...rows.slice(0, MOST),
      rows.length > MOST ? fold(`past:${regionId}`, `And ${rows.length - MOST} more`, rows.slice(MOST)) : null] : [fine('Nothing is kept of it now.')];
  }));
}
