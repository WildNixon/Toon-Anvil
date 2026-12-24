/**
 * Words typed on the Deck about a faction or a pin that another screen removed
 * meanwhile. Their field is gone and nothing can save them there, so they
 * wait at the top of the Deck until the DM keeps them or throws them away.
 */

import { drafts, el, toast } from '../../core/store.js';
import { addPage, newPart } from '../../core/pages.js';

const seen = new Map();   // 'agenda:<id>' or 'pin:<id>' -> { name, campaignId, mapId }
const FIELD = { label: 'Name', tell: 'Players read', note: 'Your note' };

/** The strip, or null. `map` is the one on the Deck, `maps` all there are. */
export function lostWords({ campaign, map, maps, redraw }) {
  const campaignId = campaign.id;
  const here = new Set();
  const see = (key, name, mapId = null) => { here.add(key); seen.set(key, { name, campaignId, mapId }); };
  for (const f of campaign.factions || []) see(`agenda:${f.id}`, f.name);
  for (const p of map?.pins || []) see(`pin:${p.id}`, p.label, map.id);
  // A pin of another map is not gone: only its own map can say so.
  const gone = (key, it) => !here.has(key) && it.campaignId === campaignId
    && (!it.mapId || it.mapId === map?.id || !maps.some((m) => m.id === it.mapId));

  const strips = [...seen].filter(([key, it]) => gone(key, it)).map(([key, it]) => {
    const mine = [...drafts].filter(([k, d]) => (k === key || k.startsWith(`${key}:`)) && !d.sending && d.text.trim());
    if (!mine.length) return null;
    const name = it.name || (it.mapId ? 'A pin' : 'A faction');
    const said = mine.map(([k, d]) => [FIELD[k.slice(key.length + 1)], d.text.trim()]);
    const forget = () => { for (const [k] of mine) drafts.delete(k); redraw(); };
    let going = false;
    return el('div', { class: 'strip is-trouble', role: 'status', 'data-lost': key },
      el('div', { class: 'grow' }, el('strong', {}, `${name} was removed on another screen.`), ' What you typed is not saved:',
        said.map(([label, text]) => el('p', { class: 'lost-text' }, label ? `${label}: ${text}` : text))),
      el('div', { class: 'btnrow' },
        el('button', { type: 'button', class: 'act small', onClick: async () => {
          if (going) return;
          going = true;
          try {
            await addPage({ campaignId, kind: 'lore', name,
              parts: [newPart(said.map(([label, text]) => (label ? `${label}: ${text}` : text)).join('\n\n'))] });
          } catch (err) { going = false; toast(err.message || String(err), 'bad'); return; }
          toast(`${name} is a page in the World book, hidden from players`, 'ok');
          forget();
        } }, 'Keep it in the World book'),
        el('button', { type: 'button', class: 'act ghost small', onClick: forget }, 'Throw it away')));
  }).filter(Boolean);
  return strips.length ? el('div', {}, strips) : null;
}

/** The DM removed it here and was asked first: nothing waits. */
export const letGo = (key) => {
  for (const k of [...drafts.keys()]) if (k === key || k.startsWith(`${key}:`)) drafts.delete(k);
};
