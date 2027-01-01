/**
 * The right side of the DM's desk, the same on every tab: what waits for the
 * DM, the helper, what they looked up, the party with what they notice, the dice, and the
 * tools that are used now and then, folded.
 *
 * Nothing here is a second copy. The fight's own questions are fightdesk.js, a
 * trade is ui/trade.js, the table's levers and the voices are stage.js.
 */

import { el, getState, keepsPlace } from '../../core/store.js';
import * as session from '../../core/session.js';
import { card, shows, trades } from '../../ui/trade.js';
import { besidePlace } from '../../ui/beside.js';
import { sceneHeard } from './studio-scene.js';
import { anyLines } from './lines.js';
import { diceRail } from '../../ui/components/dicerail.js';
import { doneStrip } from '../../ui/components/liveside.js';
import { callShown, castsWaiting, hitsWaiting, lain, momentsWaiting, shocksWaiting, state as fight } from './runner.js';
import * as desk from './fightdesk.js';
import { partyPanel } from './party.js';
import { hiddenPanel } from './hidden.js';
import { readyList } from './reveal.js';
import { suggestedPanel } from './suggested.js';
import { deskTools } from './stage.js';
import { isAway } from '../../core/campaign.js';
import { takeOutButton } from './wind-down.js';
import { btn, fine, fold } from './screen-parts.js';
import { isSeated } from '../../core/words.js';
import { wordsPanel } from '../../ui/words.js';
import { writeTo } from './herodesk.js';
import { startSession } from '../lobby/begin.js';
import { rolledHere, tablesFold } from './ruletables.js';
import { clingFold, dueLines } from './afflictions.js';
import { dangerFold } from './dangers.js';
import { newsFold } from './news.js';
import { helperCard } from './helper.js';
import { spokenNote } from './spoken-note.js';
import { nameOf } from './pointing.js';
import { sideWaits } from './columns.js';
import { reads } from './desk-read.js';

/** Everything somebody waits for an answer to. On Combat the fight's own stand with the fight. */
function waiting(S, tab) {
  const host = el('section', { class: 'desk-waits', 'aria-label': 'Waiting for you' });
  const many = el('span', { class: 'chip warn' });
  const list = el('div', { class: 'desk-waits-list' });
  const none = el('p', { class: 'muted fine' }, 'Nobody waits for you.');
  host.append(el('h2', { class: 'desk-side-name' }, 'Waiting for you ', many), list, none);
  const asked = castsWaiting().length + hitsWaiting().length + shocksWaiting().length + momentsWaiting().length + rolledHere().length + (callShown() ? 1 : 0);
  if (tab !== 'combat' && asked) {
    list.append(...desk.top({ characters: getState().characters || [], sources: S.ctx.sources(), monsters: S.ctx.monsters, redraw: S.redraw }));
  }
  // Nobody waits for it, and it is told once: above the order on Combat, or in what top() says.
  else if (tab !== 'combat') list.append(...desk.phoneLines({ characters: getState().characters || [] }));
  const due = dueLines(S.redraw);
  list.append(...due);
  const said = suggestedPanel({ campaign: S.campaign, redraw: S.redraw });
  if (said) list.append(said);
  const offers = el('div', { class: 'desk-trades' });
  list.append(offers);
  shows(offers, () => {
    const open = session.isOpen() ? trades().filter((t) => t.state === 'waiting') : [];
    offers.replaceChildren(...open.map((t) => card(t)));
    const n = open.length + (tab === 'combat' ? 0 : asked) + due.length + (said ? 1 : 0);
    many.textContent = String(n);
    many.hidden = !n;
    // Whoever waits comes before the helper, and with nobody the helper is first (screen.css).
    host.toggleAttribute('data-waits', Boolean(n));
    none.hidden = Boolean(n);
    sideWaits(n);              // folded away, the side still says so
  });
  return host;
}

/** The evening itself, on Main: it begins and ends here as it does in the Lobby. */
function tonight(S) {
  if (!S.campaign) return null;
  const away = isAway(S.campaign);
  const on = session.isOpen() && session.started();
  return el('section', { class: 'desk-tonight', 'aria-label': 'Tonight' }, el('h2', { class: 'desk-side-name' }, 'Tonight'),
    away ? takeOutButton(S, 'scr:back') : on ? null : btn('Start the session', () => S.act(() => startSession('screen')), { keep: 'scr:start' }),
    fine(away ? 'It is put away. No session starts in it before it is out again.' : on ? '"Stop for tonight" at the top ends it. What was not used goes on the next prep sheet, and you can write the recap.' : session.isOpen() ? 'Everybody leaves the Lobby with you.' : 'It opens the table too. The code for the players is under Get ready.'));
}

/** The Stage's tools, made once for each drawing: Combat has one of them, the side the rest. */
export const toolsFor = (S, onCampaign) => deskTools({ ctx: S.ctx, campaign: S.campaign, npcs: S.people, redraw: S.redraw, onCampaign });

/** The party, a hero to a line. Their names show their numbers. */
function party(heroes, S) {
  const panel = el('div', { class: 'desk-party' }, partyPanel(heroes, S.ctx.sources(), { packs: true, saves: false }));
  panel.querySelectorAll('.party-who').forEach((cell, i) => {
    const tag = cell.querySelector('.hero-tag');
    const name = nameOf('hero', heroes[i].id, [...tag.childNodes], { class: 'hero-tag', keep: `hero:${heroes[i].id}` });
    if (tag.dataset.class) name.dataset.class = tag.dataset.class;
    tag.replaceWith(el('span', { class: 'party-name' }, name, isSeated(heroes[i].id) ? writeTo(heroes[i].id, heroes[i].name || 'Unnamed', { small: true }) : null));
    cell.removeAttribute('title');       // it is among the numbers
  });
  return panel;
}

export function deskSide(S, tab, tools) {
  const heroes = getState().characters || [];
  return keepsPlace(`desk-side:${tab}`, el('aside', { class: 'desk-side', 'aria-label': 'Beside the work' },
    waiting(S, tab),
    helperCard(S, tab),
    spokenNote(S),
    tab === 'main' ? tonight(S) : null,
    // On a large screen it stands with what is read.
    reads(S) ? null : besidePlace(),
    session.isOpen() && fight.started ? doneStrip(fight.round || 0, fight.fightId) : null,
    // Who hides, and what each foe makes of it.
    hiddenPanel(heroes, { foes: fight.combatants, statOf: (c) => (c.kind === 'pc' ? null : desk.statOf(c, S.ctx.monsters)), laid: lain, redraw: S.redraw }),
    party(heroes, S),
    el('p', { class: 'side-dice' }, btn('Roll dice', () => desk.dice(null, S.ctx.monsters), { keep: 'side:dice' })),
    session.isOpen() ? fold('dice', 'Dice', diceRail(heroes), true) : null,
    session.isOpen() ? fold('words', 'Words', wordsPanel(), true) : null,
    newsFold(S),
    tablesFold(S.campaign, S.redraw),
    clingFold(S.campaign, S.redraw),
    dangerFold(S.campaign, S.redraw),
    tools.table,
    // The world has it in the middle.
    S.campaign && S.height?.h !== 'world' ? readyList(S.campaign) : null,
    sceneHeard(S),
    fold('ambience', 'Ambience', tools.ambience),
    fold('lines', 'Spoken lines', anyLines()),
    fold('voice', 'Voice', tools.voice)));
}
