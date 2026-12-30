/**
 * WHAT A PLAYER KEEPS of a campaign that is over: its story as it was told, the
 * last word, what became of those they met, their deeds, and their hero as they
 * are. It stands on Story, on a phone behind the first row and else on top.
 *
 * Nothing is chosen here. The server sends a player `life` only of a campaign
 * the DM finished and gave them (player_life in tools/table.py), and the recaps
 * are the ones that were shown. It is there too when the table plays another
 * campaign by now, or the DM has put this one away.
 */

import { classNamed, el, getState, md, plainLinks } from '../../core/store.js';
import { db } from '../../core/db.js';
import { awardedDeeds, dateInWords } from '../../core/deeds.js';
import { partsOf } from '../../core/pages.js';
import { deedArt } from '../../ui/art.js';
import { shownRecaps } from '../table/notes.js';

let over = [];

/** Which campaigns there is something to keep of. True when it is not what it was. */
export async function readKept() {
  const was = JSON.stringify(over);
  const heroes = getState().characters || [];
  const mine = heroes.find((h) => h.id === getState().characterId)?.campaignId;
  // Their own hero's first, for a table that played two.
  over = (await db.list('campaigns').catch(() => over)).filter((c) => c.life?.over === true || (c.life?.finishedAt && c.life.kept === true))
    .sort((a, b) => (b.id === mine) - (a.id === mine));
  return was !== JSON.stringify(over);
}

/** Their names, or none. */
export const keptOf = () => over.map((c) => c.name || 'The campaign');

const paragraphs = (text) => el('div', { html: md(text) });

function heroNow(hero) {
  if (!hero) return null;
  const kinds = (hero.classes || []).map((c) => `${classNamed(c.class)} ${c.level}`).join(' and ');
  return el('section', { class: 'kept-part', 'aria-label': 'Your hero' }, el('h4', {}, 'Your hero, as they are now'), el('p', {}, el('strong', {}, hero.name || 'Unnamed'), kinds ? `, ${kinds}` : ''));
}

function one(c, log) {
  const { characters, characterId } = getState();
  const hero = (characters || []).find((h) => h.id === characterId && (!h.campaignId || h.campaignId === c.id));
  const { lastWord, fates = [] } = c.life;
  const recaps = [...shownRecaps(c)].reverse().filter((r) => r.campaignId === c.id && partsOf(r).some((p) => p.text.trim()));
  const deeds = awardedDeeds(log.filter((e) => e.campaignId === c.id), characterId);
  // The DM at their own screen has the whole record: the same is shown as to a player.
  const told = fates.filter((f) => f && (c.life.over || f.shown === true) && f.words);
  return el('article', { class: 'panel rivets kept', 'aria-label': `${c.name}: what you keep` }, el('span', { class: 'lvl accent' }, 'What you keep'), el('h3', {}, c.name || 'The campaign'),
    lastWord ? el('section', { class: 'kept-part kept-word', 'aria-label': 'The last word' }, paragraphs(lastWord)) : el('p', { class: 'muted' }, 'It is over. This is yours to keep.'),
    told.length ? el('section', { class: 'kept-part', 'aria-label': 'What became of them' }, el('h4', {}, 'What became of them'), el('ul', { class: 'kept-fates' }, told.map((f) => el('li', {}, el('strong', {}, `${f.name}. `), plainLinks(f.words))))) : null,
    heroNow(hero),
    deeds.length ? el('section', { class: 'kept-part', 'aria-label': 'Your deeds' }, el('h4', {}, 'Your deeds'), el('ul', { class: 'deeds' }, deeds.map((d) => el('li', { class: `is-${d.tier}` }, deedArt(d.id), el('strong', {}, d.title), ' ', el('span', {}, d.line), ' ', el('small', {}, `earned ${dateInWords(d.earnedAt)}`))))) : null,
    recaps.length ? el('section', { class: 'kept-part', 'aria-label': 'The story' }, el('h4', {}, 'The story'), recaps.map((r, i) => el('details', { 'data-keep': `kept:${r.id}`, 'data-opened': 'false' },
      el('summary', {}, r.name || (r.night ? `Session ${r.night}` : `Evening ${i + 1}`)), paragraphs(partsOf(r).map((p) => p.text.trim()).filter(Boolean).join('\n\n'))))) : null);
}

/** All of it, or null when there is none. `log` is what this seat may read. */
export function keptPage(log) {
  return over.length ? el('div', { class: 'kept-all' }, over.map((c) => one(c, log))) : null;
}
