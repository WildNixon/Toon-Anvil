/**
 * The third column of the DM's Screen, on a screen that is large enough: what
 * is read. The book's words of the scene, what was looked up last, and the
 * keys of the tab. On a laptop each of them has its place on the tabs.
 */

import { el, keepsPlace } from '../../core/store.js';
import { partsOf } from '../../core/pages.js';
import { besidePlace } from '../../ui/beside.js';
import { boxField } from './adventure-pages.js';
import { bookProse } from './crossrefs.js';
import { bookLink } from './shared.js';
import { isLarge } from './desk-fit.js';
import { box, fine, fold } from './screen-parts.js';

/** Does the third column stand? While it runs, and not beside the boards of Main: no scene is read there.
    Who sets up needs the width for the work, and has the book's words on the tabs. */
export const reads = (S) => Boolean(S.run) && isLarge() && !S.board;
let page = null;
/** Do the words of this page stand in the third column now? Then a tab does not say them a second time. */
export const isRead = (id) => Boolean(id) && page === id;
/** Said before the tabs are drawn. */
export const tellRead = (S) => { page = reads(S) && S.scene ? S.scene.id : null; };

/** The words to read aloud, each with the way to show them to the players. */
export const aloudParts = (S) => S.found.aloud.map((p) => el('div', { class: 'scr-aloud' }, ...bookProse(p.text, S.scene, S.pages),
  boxField(S.scene, p, { savedText: () => p.text }, null, { pages: () => S.pages, put: S.put, press: (work) => S.act(work) })));

function words(S) {
  if (!S.scene) return box('What the book says', fine('With a scene, its words stand here.'));
  const rest = partsOf(S.scene).filter((p) => p.as !== 'read');
  const inside = [...aloudParts(S), ...rest.flatMap((p) => bookProse(p.text, S.scene, S.pages))];
  const text = keepsPlace(`read:${S.scene.id}`, el('div', { class: 'scr-text', tabindex: '0', role: 'group', 'aria-label': `The words of ${S.scene.name || 'this scene'}` }, inside.length ? inside : fine('No text on this page.')));
  const made = box('What the book says', el('h3', {}, S.scene.name || 'No name'), text,
    el('p', { class: 'fine' }, S.scene.bookPage ? `Page ${S.scene.bookPage} of the book. ` : null, bookLink('pages', S.scene.id, 'Open it in the World book')));
  made.classList.add('desk-words');
  return made;
}

/** `keys` is the list of desk-keys.js, for it stands there and nowhere else. */
export function deskRead(S, tab, keys) {
  const here = keys.filter((k) => k.group === 'On every tab' || (tab === 'combat' && k.group === 'In a fight'));
  return el('aside', { class: 'desk-read', 'aria-label': 'What you read' }, words(S), besidePlace(),
    fold('keys', 'Keys', [el('dl', { class: 'read-keys' }, here.flatMap((k) => [el('dt', {}, el('kbd', {}, k.shows)), el('dd', {}, k.says)])), fine('? shows all of them.')], true));
}
