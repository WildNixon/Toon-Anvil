/**
 * "The players met": people a player wrote down and the World book does not
 * have. A phone may not write in the DM's People, so the line in the Story is
 * all there is of them until the DM takes them in here. It stands in the World
 * book, and where an evening ends.
 */

import { el, inTurn, inWords, repaint, selfPainting, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign, metOnly, writePerson } from '../../core/campaign.js';
import { logOf } from '../../core/events.js';
import { heroName } from '../../core/reveal.js';

let events = [];
let people = null;                    // null until they were read: nobody is new before that
let ready = false;
let hearing = false;
const turn = inTurn();
const MANY = 12;

async function read() {
  if (!session.isDm()) return;
  const was = JSON.stringify([events.length, people?.map((p) => [p.name, p.campaignId])]);
  ready = true;
  try { [events, people] = await Promise.all([logOf(['npc_met']), db.list('npcs')]); } catch { ready = false; return; /* the last list stands */ }
  if (JSON.stringify([events.length, people.map((p) => [p.name, p.campaignId])]) !== was) repaint('data-met');
}

/** `then(what)` runs after a press that saved: 'npcs' or the campaign as it is now. `cast()` are the people as that screen has them, where it reads them itself. */
export function metBox(campaign, { open = false, cast = () => people, then = () => {} } = {}) {
  if (!campaign) return null;
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { people = null; ready = false; read(); });
    live.subscribe(['npcs', 'events'], (news) => (news.gap || news.changes.some((c) => c.id !== 'check') ? read() : null));
  }
  if (!ready) read();
  let now = campaign;
  const press = async (work, said) => {
    const doing = turn(work);
    if (!doing) return;
    try { then(await doing); toast(said, 'ok'); } catch (err) { toast(err.message || String(err), 'bad'); }
    await read();
    repaint('data-met');
  };
  const row = (m) => el('div', { class: 'quest-offer', 'data-person': m.key },
    el('span', { class: 'grow' }, el('strong', {}, m.name), ` ${[m.by.length ? `Met by ${inWords(m.by.map((id) => heroName(id)))}` : 'Met', m.where && `in ${m.where}`].filter(Boolean).join(' ')}.${m.want ? ` Wants: ${m.want}` : ''}`),
    el('div', { class: 'btnrow' },
      el('button', { class: 'act small', type: 'button', 'data-keep': `met:add:${m.key}`, 'aria-label': `Add to People: ${m.name}`,
        onClick: () => press(async () => {
          await writePerson({ name: m.name, where: m.where, want: m.want }, { campaignId: now.id }, { met: true });
          live.wake('npcs');
          return 'npcs';
        }, `${m.name} is in People, and players can see them`) }, 'Add to People'),
      el('button', { class: 'act ghost small', type: 'button', 'data-keep': `met:leave:${m.key}`, 'aria-label': `Leave it: ${m.name}`,
        onClick: () => press(async () => {
          now = await changeCampaign(now, (c) => { c.metLeft = [...new Set([...(Array.isArray(c.metLeft) ? c.metLeft : []), m.key])]; });
          return now;
        }, 'Left as it is') }, 'Leave it')));
  return selfPainting('data-met', () => {
    const list = people && session.isDm() ? metOnly(events, cast() || people, now) : [];
    if (!list.length) return [];
    return [el('details', { class: 'desk-fold quest-offers', 'data-keep': 'met', 'data-opened': String(open), open: open || null },
      el('summary', {}, `The players met, and not in the World book: ${list.length}`), list.slice(0, MANY).map(row),
      list.length > MANY ? el('p', { class: 'muted fine' }, `And ${list.length - MANY} more, once these are done.`) : null)];
  }, {});
}
