/**
 * Removing a hero, for the DM: the same button in the Lobby and on the Party
 * tab. It asks, and offers a file of the hero first. One that somebody plays,
 * or that stands in the fight that is on, is not removed.
 */

import { el, getState, saveJson, setState, toast } from '../core/store.js';
import { db } from '../core/db.js';
import * as session from '../core/session.js';
import { selectCharacter } from '../app.js';
import { actionSheet } from './kit.js';
import { freeButton } from './seats.js';

const holderOf = (id) => (session.current()?.profiles || []).find((p) => (p.characterIds || []).includes(id)) || null;
const inFight = async (id) => {
  const { state } = await import('../modes/dm/runner.js');
  return Boolean(state.started) && state.combatants.some((c) => c.characterId === id);
};

export function removeButton(hero, after = () => {}) {
  const name = hero.name || 'Unnamed';
  const by = session.isOpen() ? holderOf(hero.id) : null;
  if (by) {
    return el('span', { class: 'btnrow' }, el('span', { class: 'muted fine' }, `${by.name} plays ${name}.`), by.role === 'player' ? freeButton(by, after) : null);
  }
  return el('button', { type: 'button', class: 'act ghost small', 'data-keep': `hero:remove:${hero.id}`, 'aria-label': `Remove ${name}`, onClick: async () => {
    if (await inFight(hero.id)) { toast(`${name} is in the fight that is on. End it first.`, 'warn'); return; }
    const how = await actionSheet({ title: `Remove ${name} from this computer? ${db.mode === 'server' ? 'The computer keeps its daily copy for 14 days. ' : ''}With a file, "Import JSON" in Build brings them back at any time.`,
      actions: [{ id: 'file', label: 'Save a file, then remove' }, { id: 'go', label: 'Remove without a file' }] });
    if (!how) return;
    try {
      // Somebody may have sat down with them while the question stood there.
      if (session.isOpen()) await session.refresh();
      if (session.isOpen() && holderOf(hero.id)) { toast(`${holderOf(hero.id).name} plays ${name} now. Nothing was removed.`, 'warn'); after(); return; }
      if (how === 'file') saveJson(`${name.replace(/\W+/g, '-').toLowerCase() || 'hero'}.json`, await db.get('characters', hero.id) || hero);
      await db.del('characters', hero.id);
      const characters = await db.list('characters');
      const was = getState().character?.id === hero.id;
      setState({ characters });
      if (was) await selectCharacter(characters[0]?.id || null);
      toast(`${name} is removed`, 'ok');
    } catch (err) { toast(err.message || 'Not removed: the server is not answering. Try again.', 'bad'); }
    after();
  } }, 'Remove');
}

/** All the heroes of this computer, with the button beside each. Null when there are none, and for a player. */
export function heroesFold(after) {
  const heroes = (getState().characters || []).filter((h) => h && !h._error);
  if (!heroes.length || (session.isOpen() && !session.isDm())) return null;
  const classes = (h) => (h.classes || []).map((k) => `${k.class} ${k.level}`).join(' / ') || 'level 0';
  return el('details', { class: 'more lobby-heroes', 'data-keep': 'lobby:heroes', 'data-opened': 'false' },
    el('summary', {}, `Heroes on this computer (${heroes.length})`),
    el('ul', { class: 'resume' }, heroes.map((h) => el('li', {}, el('div', {}, el('strong', {}, h.name || 'Unnamed'), el('small', {}, classes(h))), removeButton(h, after)))));
}
