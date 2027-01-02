/**
 * The long works of the helper, on its card: what one would cost and what it
 * sends, Start, how far it is, and how it ended. The asking itself is lots.js.
 *
 * A book is a good deal more than a few words. So a press on the offer sends
 * nothing yet: it opens this, which names the company, the parts and the price.
 */

import { el } from '../../core/store.js';
import { dealName, inCents } from '../../core/providers.js';
import { closeLot, loseLot, lotAtWork, lotEnded, lotStrip, lotTerms, nightStrips, saveLot, startLot } from './lots.js';
import { isHere, rungName } from './screen-model.js';
import { offerOf } from './helper-offers.js';
import { btn, fine } from './screen-parts.js';
import { along } from './voice.js';
import { packOf } from './realm-here.js';
import { realmLeaves } from '../../core/realm.js';
import { leavesWords } from '../../core/book-voice.js';

let open = null;            // { id, campaign, rung, title, leaves, work, deal, trouble, busy }
let turn = 0;
export const longOpen = () => open?.id || null;

/** Show what this would cost. `facts` are the helper's, `rung` the one it would be done on, `paint` draws the card. */
export async function askLong(id, facts, rung, paint) {
  const o = offerOf(id);
  const mine = turn += 1;
  open = { id, campaign: facts.S.campaign?.id || '', rung, work: null, manner: null, ...o.words(facts), deal: null, trouble: '' };
  paint();
  const asked = await Promise.resolve().then(() => o.work(facts)).catch((err) => ({ refusal: err.message || String(err) }));
  if (mine !== turn || !open) return;
  if (!asked || asked.refusal) { open.trouble = asked?.refusal || 'There is nothing to ask about it any more.'; paint(); return; }
  // How the book is written goes behind the system words, the same for every question, so that the book is remembered.
  const manner = along(facts.S.campaign, o.job);
  const work = manner.said ? { ...asked, system: manner.system(asked.system), samples: manner.said.samples || undefined, about: { ...asked.about, passages: manner.said.passages.map((p) => p.text) } } : { ...asked, system: manner.system(asked.system) };
  Object.assign(open, { work, manner: manner.said, world: realmLeaves(packOf(facts.S.campaign), o.job, { facts: false }) });
  const got = await lotTerms(work, rung);
  if (mine !== turn || !open) return;
  if (got.ok) open.deal = got; else open.trouble = got.reason;
  paint();
}

async function begin(paint, night = false) {
  const mine = open;
  mine.busy = night ? 'night' : 'now';
  mine.trouble = '';
  paint();
  const got = await startLot(mine.work, mine.rung, mine.deal, night);
  mine.busy = '';
  if (got.ok) { if (open === mine) open = null; } else { mine.trouble = got.reason; if (got.terms) mine.deal = got.terms; }
  paint();
}

const about = (cents) => (cents === null || cents === undefined ? 'It gives no price.' : `${inCents(cents).replace(/^./, (c) => c.toUpperCase())}.`);

/** What it costs, in lines. */
function costLines({ deal, leaves, manner, world }) {
  const too = `${manner ? leavesWords(manner, { samples: deal.samples === true }) : ''}${world || ''}`;
  const asks = `${deal.questions} question${deal.questions === 1 ? '' : 's'}`;
  const again = deal.againCents !== null && deal.againCents !== undefined && deal.againCents < deal.cents * 0.8;
  return [
    deal.paid ? fine(el('strong', {}, `${rungName(deal)}, ${asks}. ${about(deal.cents)}`), again ? ` ${about(deal.againCents)} if the same words were read in the last five minutes.` : '')
      : fine(el('strong', {}, `${isHere(deal) ? 'Here' : 'Your Ollama on another computer'}, ${asks}, free.`), ' It can take a long while.'),
    isHere(deal) ? fine('Nothing leaves this computer.')
      : fine(`${leaves.replace(/^./, (c) => c.toUpperCase())} leaves this computer and goes to ${dealName(deal)}${deal.automatic ? ', chosen by itself' : ''}.${too ? ` With it goes ${too.replace(/^, and /, '')}.` : ''}${deal.keptDays ? ` The company keeps it for up to ${deal.keptDays} days.` : ''}`),
    deal.parts > 1 ? fine(`It is too long for this model in one go, so it is read in ${deal.parts} parts. What hangs together over two parts can be missed.`) : fine('It is read whole, in one go.')];
}

/** The part of the card for it, or nothing. `noRoom` says whether tonight's limit has no room for a price. */
export function longPart(S, { paint, noRoom, settings }) {
  const strip = lotStrip('helper:long:stop');
  const ended = lotEnded();
  if (open && open.campaign !== (S.campaign?.id || '')) open = null;
  // Where Close was, Keep stands next: a double click throws nothing away.
  const out = [strip, ended && !strip ? el('div', { class: `strip${ended.bad ? ' is-trouble' : ''}`, role: 'status' }, el('span', { class: 'grow' }, ended.words), ...(ended.losing ? [btn('Throw away', () => loseLot(), { keep: 'helper:long:lost' }), btn('Keep', () => loseLot(true), { keep: 'helper:long:hold' })]
    : ended.waits ? [btn('Save it now', saveLot, { keep: 'helper:long:save' }), btn('Close', () => loseLot(), { name: 'Close, and throw away what is not saved', keep: 'helper:long:lose' })]
      : [btn('Close', closeLot, { name: 'Close this message', keep: 'helper:long:close' })])) : null, ...nightStrips('helper:night')];
  if (open && !lotAtWork()) {
    const full = open.deal && noRoom(open.deal);
    const night = open.deal?.overnight;
    const late = night && noRoom({ ...open.deal, cents: night.cents });
    // Half is what the service takes. Asked in other questions it can come to more than half of the price above.
    const half = night && night.cents <= open.deal.cents * 0.55;
    out.push(el('div', { class: 'helper-long', role: 'group', 'aria-label': open.title }, el('strong', {}, open.title),
      ...(open.deal ? costLines(open) : open.trouble ? [] : [fine('Asking what it costs. Nothing is sent yet.')]),
      open.trouble ? el('p', { class: 'fine', role: 'alert' }, open.trouble, ' ', open.deal ? null : settings()) : null,
      full ? fine(`Tonight's limit has no room for this${night && !late ? ' at once' : ''}. Settings can raise it.`) : null,
      night && !late ? fine(el('strong', {}, `Overnight: ${inCents(night.cents)}.`), ' It may take up to a day. You can close the app, and it is laid down when it is back.') : null,
      el('div', { class: 'btnrow' }, open.deal && !full ? btn(open.busy === 'now' ? 'Starting' : 'Start', () => begin(paint), { kind: 'small', off: Boolean(open.busy), keep: 'helper:long:start', name: `Start: ${open.title}` }) : null,
        night && !late ? btn(open.busy === 'night' ? 'Sending' : half ? 'Overnight, half the price' : 'Overnight, for less', () => begin(paint, true), { off: Boolean(open.busy), keep: 'helper:long:night', name: `Overnight: ${open.title}` }) : null,
        btn('Not now', () => { open = null; turn += 1; paint(); }, { keep: 'helper:long:no' }))));
  }
  return out.filter(Boolean);
}
