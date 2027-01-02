/**
 * The numbers behind a name on the DM's Screen. A pointer that rests on it
 * shows them, and a press puts the same beside the work, where they stay.
 *
 * A name says what it is by data-tells="kind:id": a hero, a person, a foe out
 * of the bestiary, a rule, a check of the scene. A name in a text of the DM's
 * is a link (.ref) and is read by its own mark. The fighters of a fight have
 * more to do, and are row-menu.js, which also draws what shows under the
 * pointer, for both.
 */

import { el, getState, plainLinks, selfPainting, sign, sources } from '../../core/store.js';
import { compendium } from '../../core/db.js';
import { ABILITIES, ABILITY_NAMES, CONDITIONS } from '../../core/rules2024.js';
import { standingWords } from '../../core/regard.js';
import { needWords, oddsOf, oddsWords } from '../../core/screen.js';
import { isWide, putBeside } from '../../ui/beside.js';
import { showSheet } from '../../ui/kit.js';
import { isDesk } from './desk-fit.js';
import { attackLines, slotsLeft, speedOf } from './fighter.js';
import { passive } from './party.js';
import { bookLink, openEntry, openMonster, openPack } from './shared.js';
import { isSeated } from '../../core/words.js';
import { write } from '../../ui/words.js';
import { checkName, percent } from './screen-parts.js';

let S = null;
let card = null;             // { host, kind, id, scene }: what a press put beside the work last
/** What the open screen stands on: said before each drawing. A card that stands beside the work says the new numbers. */
export function tellNames(now) {
  S = now;
  // A check is known by its place in the scene, so the next scene has another one there.
  if (card && (card.kind !== 'check' || card.scene === S.scene?.id)) card.host.paint();
}

let rules = null;
/** The conditions, read when somebody first asks for one. */
const readRules = async () => { rules ||= await compendium('conditions'); return rules; };

const lines = (name, ...rest) => [el('strong', {}, name), ...rest.flat().filter(Boolean).map((t) => el('span', {}, t))];
const plain = (t) => String(t || '').replace(/_/g, '');

/** "2" is the third check of the scene, "0.spot" what shows its first trap. */
const checkAt = (id) => { const [n, part] = String(id).split('.'); return part ? S.found.traps[n]?.[part] : S.found.checks[n]; };

const ABOUT = {
  hero: (id) => {
    const d = S.everyone.find((h) => h.id === id);
    return d && lines(d.name, [`HP ${d.hp.current}/${d.hp.max}`, `AC ${d.ac}`, `Speed ${speedOf(null, d)}`].join(' \u00b7 '),
      `Passive Perception ${passive(d, 'perception')}, Investigation ${passive(d, 'investigation')}, Insight ${passive(d, 'insight')}`,
      `Saves: ${ABILITIES.map((a) => `${ABILITY_NAMES[a].slice(0, 3)} ${sign(d.saves[a].mod)}`).join(', ')}`, `Initiative ${sign(d.initiative)}`,
      d.conditions?.length ? d.conditions.join(', ') : null, slotsLeft(d), attackLines({ d }).slice(0, 3));
  },
  person: (id) => {
    const p = S.people.find((x) => x.id === id);
    const note = plainLinks(String(p?.notes?.at?.(-1) || ''));
    return p && lines(p.name || 'No name', `Standing: ${standingWords(Number(p.disposition) || 0)}`, p.where && `Where: ${plainLinks(p.where)}`, p.want && `Wants: ${plainLinks(p.want)}`, note && note.slice(0, 240));
  },
  foe: (id) => {
    const m = (S.ctx.monsters || []).find((x) => x.id === id);
    return m && lines(m.name, [`HP ${m.hp}`, `AC ${m.ac}`, `Speed ${speedOf(m, null)}`, `CR ${m.crText ?? m.cr ?? '?'}`].join(' \u00b7 '), attackLines({ stat: m }).slice(0, 4));
  },
  rule: (id) => {
    const c = rules?.find((x) => x.id === id);
    return c ? lines(c.name, plain(c.text).split(/\n+/)) : null;
  },
  check: (id) => {
    const c = checkAt(id);
    if (!c) return null;
    const words = [c.text, c.cost !== c.text && c.cost].filter(Boolean);
    if (!S.heroes.length) return lines(checkName(c), words);
    const odds = oddsOf(S.heroes, c.ask, c.dc, getState().tableRules, sources().equipment);
    return lines(checkName(c), words, `${oddsWords(odds)}.`, odds.each.map((h) => `${h.name}: ${percent(h.p)} (${needWords(h)})`),
      odds.each.length > 1 ? `One of them making it: ${percent(odds.any)}` : null);
  },
};
const LINKS = { people: 'person', heroes: 'hero', monsters: 'foe' };
const split = (t) => [t.slice(0, t.search(/[:/]/)), t.slice(t.search(/[:/]/) + 1)];
const whatIs = (node) => {
  if (node.dataset.tells) return split(node.dataset.tells);
  const [kind, id] = split(node.dataset.link || ':');
  return [LINKS[kind], id];
};

/** What has numbers to show. */
export const NAMES = '[data-tells], .ref[data-link^="people/"], .ref[data-link^="heroes/"], .ref[data-link^="monsters/"]';
/** They, as nodes, or null when there is nothing to say. A rule may have to be read first. */
export async function about(node) {
  const [kind, id] = whatIs(node);
  if (!S || !ABOUT[kind]) return null;
  if (kind === 'rule') await readRules().catch(() => {});
  return ABOUT[kind](id) || null;
}

/** The press: the same, where it stays. A foe has its whole stat block. */
async function put(kind, id) {
  if (kind === 'foe') { openMonster(id); return; }
  if (kind === 'rule') await readRules().catch(() => {});
  const all = ABOUT[kind](id);
  if (!all) return;
  let last = all;            // somebody who is gone meanwhile keeps the numbers they had
  const text = () => {
    const host = selfPainting('data-about', () => { last = ABOUT[kind](id) || last; return [...last.slice(1), kind === 'person' ? el('p', {}, bookLink('people', id, 'Open in the World book')) : null,
      kind === 'hero' ? el('p', {}, el('button', { type: 'button', class: 'act ghost small', 'data-keep': `about:pack:${id}`, onClick: () => openPack(id) }, 'Open the pack'), ' ', el('button', { type: 'button', class: 'act ghost small', 'data-keep': `about:page:${id}`, onClick: () => openEntry('heroes', id) }, 'Their page'),
      isSeated(id) ? [' ', el('button', { type: 'button', class: 'act ghost small', 'data-keep': `about:write:${id}`, onClick: () => write(id) }, 'Write to them')] : null) : null]; }, { class: 'about-card' });
    card = { host, kind, id, scene: S.scene?.id };
    return host;
  };
  if (isWide()) putBeside(all[0].textContent, text()); else await showSheet(all[0].textContent, text);
}

/** A name to rest on and to press. */
export const nameOf = (kind, id, words, more = {}) => el('button', { type: 'button', class: `about-name${more.class ? ` ${more.class}` : ''}`, 'data-tells': `${kind}:${id}`, 'data-keep': more.keep || null, onClick: () => put(kind, id) }, words);
/** A person of the cast. While the DM plays, a press keeps them in the evening. While they set up it opens the World book, where things are changed. */
export const personName = (now, p) => (now.run && isDesk() ? nameOf('person', p.id, p.name || 'No name', { class: 'book-link' })
  : named(bookLink('people', p.id, p.name || 'No name', null), 'person', p.id));
const named = (node, kind, id) => { node.dataset.tells = `${kind}:${id}`; return node; };
/** The conditions of somebody as names: "Prone, Exhaustion 2". Whatever else is said stays words. */
export const ruleNames = (says) => says.split(', ').flatMap((name, i) => {
  const rule = CONDITIONS.find((c) => name === c || name.startsWith(`${c} `));
  return [i ? ', ' : '', rule ? nameOf('rule', rule.toLowerCase(), name, { keep: `rule:${rule}` }) : name];
});
