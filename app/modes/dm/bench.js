/**
 * The bench of a setting book: its sections, one by one, and what the DM makes
 * of each: a region, a faction, somebody, a quest, or lore. It is one bench for the Deck
 * and for "Bring in" on Main, so a book begun on the one goes on on the other.
 *
 * Whoever draws it says whose it is: useBench({ campaign, amend, draw }), with
 * `campaign()` the one that is on, `amend(change)` a save of it, which throws when
 * it was not saved, and `draw()`.
 */

import { el, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { newFaction, newRegion, writePerson } from '../../core/campaign.js';
import { detect, parse } from '../../homebrew/adapters.js';
import { getSections } from '../../core/shelf.js';
import { addPage } from '../../core/pages.js';
import { filedOf, keepFiled, sectionId } from '../../core/life.js';
import { MOST_KEPT, keepText } from './book-data.js';
import { guessTerrain, looksLike, powerIn, sidesIn } from '../../core/book-world.js';
import { questStart } from '../../core/quests.js';
import { forgetBook } from '../../core/books-read.js';
import { readQuests } from './quests.js';
import { bookLink } from './shared.js';
import { keepVoice } from './voice.js';

// Sections awaiting the DM's filing.
let ingest = null;   // { of, source, doc?, sections: [{ title, body, filedAs, ref }] }, `of` the campaign it is filed into
let desk = null;
export const useBench = (host) => { desk = host; };
// The review of an adventure (adventure.js) may be open as well. The one that was opened last is seen, and the other stands behind it.
let first = false;
export const benchFirst = () => first && bench() !== null;
export const benchBehind = () => { first = false; };
/** The bench, in its own campaign. In another one it is put by, and stands again when the DM comes back. */
export const bench = () => (ingest && ingest.of === desk?.campaign()?.id ? ingest : null);

export function benchPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Ingest a setting'));

  panel.append(el('p', { class: 'muted fine' },
    `${ingest.sections.length} sections from ${ingest.source}. File what `
    + 'earns a place; skip the rest.'));

  // A whole book can be a thousand sections; the panel shows the first 200
  // and says so, rather than quietly hanging the tab on DOM weight.
  const shown = ingest.sections.slice(0, 200);
  if (shown.length < ingest.sections.length) {
    panel.append(el('p', { class: 'muted fine' },
      `Showing the first ${shown.length} of ${ingest.sections.length}.`));
  }

  for (const s of shown) {
    const row = el('div', { class: 'file-row' });
    const head = el('div', { class: 'desk-row' });
    head.append(el('strong', { class: 'grow' }, s.title));
    if (s.filedAs) {
      head.append(el('span', { class: 'chip ok' }, `filed as ${s.filedAs}`));
      if (s.ref) head.append(bookLink(...s.ref, 'Open in the World book'));
      // Filed as the wrong thing, or deleted since. Until it is filed again, the list keeps what it was.
      head.append(el('button', { class: 'act ghost small', title: 'Choose again what it is. What was made of it before stays as it is.',
        'aria-label': `File it again: ${s.title}`, onClick: () => { s.filedAs = null; s.cut = false; desk.draw(); } }, 'File it again'));
    } else {
      if (s.looks === undefined) s.looks = looksLike(s.title, s.body);
      for (const [kind, act] of [
        ['region', fileAsRegion], ['faction', fileAsFaction],
        ['npc', fileAsNpc], ['quest', fileAsQuest], ['lore', fileAsLore],
      ]) {
        head.append(el('button', {
          class: `act small${s.looks === kind ? '' : ' ghost'}`,
          'aria-label': `${kind}: ${s.title}${s.looks === kind ? ' (looks like one)' : ''}`,
          onClick: () => fileIt(s, kind, act),
        }, kind));
      }
    }
    row.append(head);
    row.append(el('p', { class: 'muted fine' }, s.body.slice(0, 180) + (s.body.length > 180 ? '…' : '')));
    if (s.cut) row.append(el('p', { class: 'fine', role: 'status' }, cutLine(s)));
    panel.append(row);
  }

  panel.append(el('div', { class: 'btnrow' },
    el('button', {
      class: 'act ghost small',
      onClick: () => { ingest = null; desk.draw(); },
    }, 'Done - clear the bench')));
  return panel;
}

/** What was filed out of this book before stands as filed, also after the page was loaded again. */
function withFiled(book, sections) {
  const filed = filedOf(desk.campaign(), book);
  return sections.map((s) => { const was = filed.get(sectionId(s)); return was ? { ...s, filedAs: was.as, ref: was.ref } : s; });
}

export async function ingestFromShelf(slug, name) {
  const got = await getSections(slug);
  const rows = withFiled(name, (got.sections || [])
    .filter((s) => s.title && s.body)
    .map((s) => ({ title: s.title, body: s.body, filedAs: null })));
  if (!rows.length) {
    toast('No prose sections came out of that book', 'warn');
    return;
  }
  ingest = { of: desk.campaign()?.id, source: name, doc: slug, sections: rows, read: got };
  first = true;
  desk.draw();
}

/** Reuse the homebrew section splitter: brew.features IS heading+body. */
export function splitText(text, filename) {
  try {
    const brew = parse(detect(filename, text), text, { filename });
    const sections = (brew.features || [])
      .filter((f) => f.name && f.text)
      .map((f) => ({ title: f.name, body: f.text, filedAs: null }));
    // Paragraphs, and an empty list when nothing stands before the headings.
    const lede = [].concat(brew.flavor?.lede || []).join('\n\n');
    if (lede) sections.unshift({ title: brew.name || 'Preamble', body: lede, filedAs: null });
    if (!sections.length) {
      toast('No headed sections found - is there any # or Title-cased structure?', 'warn');
      return;
    }
    ingest = { of: desk.campaign()?.id, source: filename, sections: withFiled(filename, sections) };
    desk.draw();
  } catch (err) {
    toast(`Could not split that: ${err.message}`, 'bad');
  }
}

/** One section, once, and said when it was not saved or not all of it was. */
async function fileIt(s, kind, act) {
  if (s.filing) return;
  s.filing = true;
  const { of, source, doc, read } = ingest;
  try {
    const kept = keepText(s.body);
    s.ref = await act(s, kept.text);
    s.cut = kind !== 'lore' && kept.cut;
    s.filedAs = kind;
    if (doc) forgetBook(doc);
    if (s.cut) toast(cutLine(s), 'warn');
    // It is filed whatever becomes of this: only the list would not know it the next time.
    // The DM may have gone to another campaign meanwhile, and that one has nothing of it.
    if (desk.campaign()?.id === of) await desk.amend((c) => keepFiled(c, { book: source, id: sectionId(s), as: kind, ref: s.ref }))
      .catch(() => toast(`${s.title} is filed, but this list will not show that the next time`, 'warn'));
    if (desk.campaign()?.id === of) await keepVoice(desk.campaign(), { read: read || { sections: ingest?.sections || [] }, of: source, save: async (change) => { await desk.amend(change); return desk.campaign(); } });
  } catch (err) { toast(err.message || String(err), 'bad'); }
  s.filing = false;
  desk.draw();
}

const cutLine = (s) => `${s.title}: only the first ${MOST_KEPT.toLocaleString()} of ${
  s.body.length.toLocaleString()} letters were kept. Lore keeps all of a text.`;

// Ingested text lands where the DM points it, whole up to MOST_KEPT. Each of
// these resolves what bookLink() opens.
async function fileAsRegion(s, text) {
  const region = newRegion(s.title, guessTerrain(s.body));
  region.note = text;
  await desk.amend((c) => {
    c.regions.push(region);
    if (!c.currentRegionId) c.currentRegionId = region.id;
  });
  await logFiled(s, 'region');
  toast(`${s.title} is a region`, 'ok');
  return ['places', region.id];
}

async function fileAsFaction(s, text) {
  const { id } = newFaction(s.title);
  await desk.amend((c) => {
    // The ingested text becomes the SECRET agenda, private by default.
    c.factions.push({ ...newFaction(s.title, c.factions.length), id, agenda: text, power: powerIn(s.title, s.body) });
  });
  await logFiled(s, 'faction');
  toast(`${s.title} is a faction (agenda private)`, 'ok');
  return ['factions', id];
}

async function fileAsNpc(s, text) {
  // Hidden until shown. Somebody already known stays as they are.
  const person = await writePerson({ name: s.title, where: '', want: '', note: text, shown: false });
  await logFiled(s, 'npc');
  toast(`${s.title} is an NPC`, 'ok');
  return ['people', person.id];
}

/** A rumour, hidden, with whom it helps and crosses out of the factions there are. */
async function fileAsQuest(s, text) {
  const campaign = desk.campaign();
  const factions = campaign.factions || [];
  const side = sidesIn(s.title, s.body, factions.map((f) => f.name || ''));
  const id = (name) => factions.find((f) => f.name === name)?.id;
  const page = await addPage({ campaignId: campaign.id, kind: 'quest', name: s.title, text, source: 'ingest', ...questStart(), state: 'rumour',
    ...(side.helps ? { helpsId: id(side.helps) } : {}), ...(side.crosses ? { crossesId: id(side.crosses) } : {}) });
  await readQuests(true);
  await logFiled(s, 'quest');
  toast(`${s.title} is a quest, hidden from players`, 'ok');
  return ['pages', page.id];
}

async function fileAsLore(s) {
  const page = await addPage({ campaignId: desk.campaign().id, name: s.title, text: s.body, source: 'ingest' });
  await logFiled(s, 'lore');
  toast(`${s.title} kept as lore`, 'ok');
  return ['pages', page.id];
}

/** The Story feed sees the setup happen - quiet rows, but on the record. */
function logFiled(s, as) {
  return logAfter('section_filed', { title: s.title, as, source: ingest?.source },
    { campaignId: desk.campaign().id });
}
