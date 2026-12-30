/**
 * "The whole campaign", a box on Wind down and, once an evening was played, on
 * Get ready: what hangs loose.
 *
 * The app's own list is always there and asks nobody. With a service, or a
 * model on this computer, the helper reads every evening beside the book
 * (`check` in helper-offers.js). What it found waits on the campaign until the
 * DM throws it away, and each line leads to the evening and the scene it is about.
 */

import { el } from '../../core/store.js';
import { FOUND, checkOf, setTries } from '../../core/campaign-works.js';
import { openNow } from './after.js';
import { box, btn, fine, fold } from './screen-parts.js';
import { openInBook, openInStory } from './shared.js';

const FEW = 6;                       // of the app's own list: the rest is folded

let own = { key: '', of: '', value: null };         // { nights, items } for the campaign as it is
/** Read once for what is drawn. What it was before stands until it is there. */
function openHere(S) {
  const key = `${S.campaign.id} ${S.campaign.updatedAt} ${S.pages.map((p) => p.updatedAt).join()}`;
  if (own.key !== key) {
    const mine = { key, of: S.campaign.id, value: own.of === S.campaign.id ? own.value : null };
    own = mine;
    openNow(S).then((value) => { mine.value = value; }, (err) => { mine.value = { nights: 1, items: [], error: err.message || String(err) }; }).then(() => { if (own === mine) S.redraw(); });
  }
  return own.value;
}

const evening = (at, keep) => (!at?.n ? null : btn(`Session ${at.n}`, () => (at.page ? openInBook('pages', at.page) : openInStory(at)), { keep, name: `Look at session ${at.n}` }));
const row = (head, text, ...links) => el('li', { class: 'whole-row' }, el('div', {}, head ? el('strong', {}, `${head}. `) : null, text), el('div', { class: 'btnrow' }, ...links.filter(Boolean)));

function ownRow(S, x, i) {
  return row('', `${x.text}.`.replace(/([.!?])\.$/, '$1'), evening(x.at, `whole:own:${i}`), x.page ? btn('Open the page', () => openInBook('pages', x.page), { keep: `whole:page:${i}`, name: `Open the page: ${x.text}` }) : null);
}

function foundRow(S, x) {
  const page = x.scene && S.scenes.find((p) => p.id === x.scene.id);
  return row(FOUND[x.kind] || FOUND.other, x.text, evening(x.evening, `whole:at:${x.id}`),
    page ? btn(page.name || 'The scene', () => S.pickScene(page.id), { keep: `whole:scene:${x.id}`, name: `Go to the scene ${page.name || ''}`.trim() }) : x.scene ? fine(`${x.scene.name}, which is gone`) : null,
    btn('Throw away', () => S.save((c) => setTries(c, (t) => ({ ...t, check: { ...t.check, found: (t.check?.found || []).filter((f) => f.id !== x.id) } }))), { keep: `whole:drop:${x.id}`, name: `Throw away: ${x.text}` }));
}

/** `early`: before the end, and then only where there is something played to look at. */
export function checkBox(S, { early = false } = {}) {
  if (!S.campaign) return null;
  const now = openHere(S);
  if (early && !now?.nights) return null;
  const check = checkOf(S.campaign);
  const items = now?.items || [];
  const list = (all, make) => el('ul', { class: 'whole-list' }, all.map(make));
  const rows = items.map((x, i) => ownRow(S, x, i));
  return el('div', { 'data-end-part': 'check' }, box('What hangs loose', now?.error ? fine(now.error) : !now ? fine('Looking through the Story...') : items.length ? fine('What the app itself has as open. No model is asked for this.') : fine('The app has nothing open: no quest, no clock, no promise.'),
    rows.length ? el('ul', { class: 'whole-list' }, rows.slice(0, FEW)) : null, rows.length > FEW ? fold('whole-more', `${rows.length - FEW} more`, el('ul', { class: 'whole-list' }, rows.slice(FEW))) : null,
    check ? el('div', { class: 'whole-found' }, el('p', { class: 'scr-when' }, el('span', { class: 'chip warn' }, 'A model found this'), ` ${check.found.length ? 'Look at each one before you go by it.' : 'Nothing of it is left to look at.'}`),
      check.found.length ? list(check.found, (x) => foundRow(S, x)) : null) : null,
    now?.nights && S.can('campaign_check') ? el('div', { class: 'btnrow' }, btn(check ? 'Check it again' : 'Check the whole campaign', () => S.long('check'), { kind: check ? 'ghost small' : 'small', keep: 'whole:check', name: 'Check the whole campaign' }),
      fine('A model reads every evening beside the book. It says first what it costs and what goes.')) : null));
}
