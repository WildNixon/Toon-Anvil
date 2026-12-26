/** Species and background as cards. Every word on them is out of the compendium. */

import { el, md } from '../../core/store.js';
import { preview, movedWords } from '../../core/moved.js';
import { pickBackground, pickSpecies } from '../../core/levelup.js';
import { backgroundGifts } from '../../core/feats.js';
import { sources } from '../../core/store.js';
import { field, lazyFold, picker, sheet, update } from './bench.js';

/** "**Speed:** 30 feet" out of the words of a record that has no field for it. */
const said = (text, what) => new RegExp(`\\*\\*${what}:\\*\\*\\s*([^\\n]+)`).exec(text || '')?.[1].trim() || null;
const shut = (text) => (text || '').replace(/\s*\(see[^)]*\)/i, '').replace(/_/g, '').trim();

const speciesFacts = (s) => [['Speed', s.speed || said(s.text, 'Speed')], ['Size', shortSize(s.size || said(s.text, 'Size'))],
  ['Traits', (s.traits || []).map((t) => t.name).join(', ')]];
const shortSize = (text) => (text || '').replace(/\s*\((?=about)[^)]*\)/g, '').replace(/,? chosen when.*$/i, '') || null;

const backgroundFacts = (b) => [['Raises', b.abilityScores], ['Feat', shut(b.feat)],
  ['Skills', backgroundGifts(b).skills.join(' and ') || b.skillProficiencies], ['Tool', shut(b.toolProficiency)]];

/** What it would do to this hero, in the words the bar uses once it is chosen. */
function wouldDo(ch, change) {
  const { rows, gained, lost } = preview(ch, change, sources(), sheet().derived);
  return el('p', { class: 'would-do' }, el('b', {}, 'For this hero: '),
    [rows.length ? movedWords(rows, 6) : 'no number moves',
      gained.length ? `Gains ${gained.join(', ')}` : '', lost.length ? `Loses ${lost.join(', ')}` : ''].filter(Boolean).join('. '), '.');
}

function card(kind, item, mine, facts, choose) {
  const { character: ch } = sheet();
  const box = el('div', { class: `origin-card${mine ? ' is-mine' : ''}` },
    el('div', { class: 'origin-head' }, el('strong', { class: 'origin-name' }, item.name),
      item.custom || item.homebrew ? el('span', { class: 'chip' }, 'custom') : null,
      mine ? el('span', { class: 'chip accent' }, 'Yours') : null),
    el('dl', { class: 'origin-facts' }, facts.filter(([, v]) => v).map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v)))),
    lazyFold(`build:${kind}:${item.id}`, `About ${item.name}`, () => [
      mine ? null : wouldDo(ch, choose), el('div', { class: 'origin-words', html: md(item.text || 'No words came with it.') })]));
  if (!mine) box.append(el('button', { type: 'button', class: 'act small', onClick: () => update(choose) }, `Choose ${item.name}`));
  return box;
}

/**
 * The list of cards is folded away once one is chosen, and the plain list is
 * always there: somebody who knows what they want does not read nine cards.
 */
export function originPanel(kind, ch, compendium, extra = []) {
  const species = kind === 'species';
  const items = (species ? compendium.species : compendium.backgrounds) || [];
  const now = species ? ch.species : ch.background;
  const change = (id) => (species ? (c) => pickSpecies(c, id, sheet().derived) : (c) => pickBackground(c, id, compendium));
  const title = species ? 'Species' : 'Background';
  const panel = el('div', { class: 'panel rivets' }, el('h3', {}, title));
  const grid = el('div', { class: 'grid two' });
  grid.append(field(title, picker(items, now, (id) => update(change(id))), kind), ...extra);
  panel.append(grid);
  const cards = el('details', { class: 'fold origin-fold', 'data-keep': `build:cards:${kind}:${now ? 'have' : 'none'}`, 'data-opened': String(!now), open: !now },
    el('summary', {}, now ? `Compare all ${items.length}` : `All ${items.length}, side by side`),
    el('div', { class: 'origin-cards' }, items.map((x) => card(kind, x, x.id === now, species ? speciesFacts(x) : backgroundFacts(x), change(x.id)))));
  panel.append(cards);
  return panel;
}
