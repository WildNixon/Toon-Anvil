/**
 * The party, at a glance.
 *
 * The numbers a DM looks up constantly and currently cannot see at all: every
 * character's AC, passive Perception, passive Investigation, passive Insight,
 * saving throws, senses and speeds, side by side.
 *
 * Passive scores are the point. "Do they notice?" is asked several times a
 * session and answering it means opening each player's sheet in turn. One
 * table settles it.
 *
 * Everything comes from derive() - the same engine the player's own sheet and
 * the simulator use - so the DM's copy of a number can never disagree with the
 * player's.
 */

import { el, sign } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { countedWords } from '../../core/items.js';
import { ABILITIES, ABILITY_NAMES, fromCopper, toCopper } from '../../core/rules2024.js';
import { isVeiled } from '../../core/veil.js';
import { aboutItem } from '../shop/describe.js';
import { smithy } from '../shop/magic.js';
import { colourOf } from '../../core/session.js';
import { classOf, crest } from '../../ui/classes.js';

/**
 * Passive score for a skill: 10 + modifier.
 *
 * Perception defers to derive()'s own passivePerception rather than
 * recomputing it. Two routes to one number is how a DM's copy and a player's
 * copy end up disagreeing, which is the exact failure this screen exists to
 * prevent.
 */
export function passive(d, skill) {
  if (skill === 'perception' && Number.isFinite(d.passivePerception)) {
    return d.passivePerception;
  }
  const s = d.skills?.[skill];
  if (!s) return 10;
  return 10 + (s.mod || 0);
}

/** derive() reports senses as an object or not at all; normalise for display. */
function sensesList(d) {
  const s = d.senses;
  if (!s) return [];
  if (Array.isArray(s)) return s.map(String);
  return Object.entries(s)
    .filter(([, v]) => v)
    .map(([k, v]) => (typeof v === 'number' ? `${k} ${v}ft` : String(k)));
}

export function partyRow(character, sources) {
  const d = derive(character, sources);
  return {
    id: character.id,
    name: character.name || 'Unnamed',
    classes: (character.classes || [])
      .map((c) => `${c.class} ${c.level}`).join(' / ') || 'level 0',
    level: d.level,
    ac: d.ac,
    hp: d.hp,
    initiative: d.initiative,
    speed: d.speeds?.walk ?? 30,
    perception: passive(d, 'perception'),
    investigation: passive(d, 'investigation'),
    insight: passive(d, 'insight'),
    saves: Object.fromEntries(ABILITIES.map((a) => [a, d.saves[a].mod])),
    senses: sensesList(d),
    resistances: d.resistances || [],
    conditions: d.conditions || [],
    exhaustion: d.exhaustion || 0,
  };
}


const part = (hp) => (hp.max ? hp.current / hp.max : 1);

function heroCell(character, r) {
  const seat = colourOf(r.id);
  const look = classOf(character);
  const cell = el('th', {
    scope: 'row', class: 'party-who', dataset: seat ? { colour: seat } : {}, title: r.classes,
  }, el('span', { class: 'hero-tag', 'data-class': look }, look && crest(look, { size: 20 }), r.name));
  if (seat) cell.style.setProperty('--seat', seat);
  return cell;
}

/**
 * The party in one narrow table: who, how hurt, how hard to hit, and what
 * they notice. The rest is under it, for the moment somebody needs it.
 */
export function partyPanel(characters, sources, { packs = false, saves: open = true } = {}) {
  const panel = el('div', { class: 'panel rivets party' });
  panel.append(el('span', { class: 'lvl' }, 'The party'));

  if (!characters.length) {
    panel.append(el('div', { class: 'empty' },
      'No characters yet. Anything built in Build shows up here - including '
      + 'the players\' characters if you share a server.'));
    return panel;
  }

  const rows = characters.map((c) => partyRow(c, sources));
  const main = el('table', { class: 'party-now' });
  main.append(
    el('caption', { class: 'vh' }, `${rows.length} character${rows.length === 1 ? '' : 's'}`),
    el('tr', {}, el('td', { colspan: '3' }), el('th', { colspan: '3', scope: 'colgroup', class: 'party-passive',
      title: 'What you check without asking anyone to roll' }, 'Passive')),
    el('tr', {}, el('th', { scope: 'col' }, 'Hero'), el('th', { scope: 'col' }, 'HP'), el('th', { scope: 'col' }, 'AC'),
      ...[['Perc', 'Perception'], ['Inv', 'Investigation'], ['Ins', 'Insight']].map(([short, long]) =>
        el('th', { scope: 'col', title: `Passive ${long}` }, el('span', { class: 'vh' }, 'Pass. '), short))),
  );
  rows.forEach((r, i) => {
    const frac = part(r.hp);
    // The same words and the same edges as a row of the fight.
    const state = r.hp.current <= 0 ? 'down' : frac <= 0.5 ? 'bloodied' : frac < 1 ? 'hurt' : 'unhurt';
    const fill = el('span', { class: `hp-fill is-${state}` });
    fill.style.width = `${Math.max(0, Math.min(100, frac * 100))}%`;
    const said = [...r.conditions, r.exhaustion ? `exhaustion ${r.exhaustion}` : null].filter(Boolean);
    const who = heroCell(characters[i], r);
    if (said.length) who.append(el('div', { class: 'party-said' }, said.join(', ')));
    main.append(el('tr', {}, who,
      el('td', { class: 'party-hp' }, el('span', { class: `mono hp-${state}` }, `${r.hp.current}/${r.hp.max}`),
        el('span', { class: 'hp-track is-still', 'aria-hidden': 'true' }, fill)),
      el('td', { class: 'mono' }, String(r.ac)),
      el('td', { class: 'mono is-key' }, String(r.perception)),
      el('td', { class: 'mono' }, String(r.investigation)),
      el('td', { class: 'mono' }, String(r.insight))));
  });
  panel.append(main);

  // Looked up in a different moment ("everyone make a Dex save").
  const saves = el('table', { class: 'party-saves' });
  saves.append(el('tr', {}, el('th', { scope: 'col' }, 'Hero'),
    ...ABILITIES.map((a) => el('th', { scope: 'col', title: ABILITY_NAMES[a] }, ABILITY_NAMES[a].slice(0, 3)))));
  for (const r of rows) {
    saves.append(el('tr', {}, el('th', { scope: 'row' }, r.name),
      ...ABILITIES.map((a) => el('td', { class: 'mono' }, sign(r.saves[a])))));
  }
  panel.append(el('details', { class: 'desk-fold', open: open || null, 'data-keep': 'party:saves', 'data-opened': String(open) },
    el('summary', {}, 'Saving throws'), saves));

  const about = el('dl', { class: 'party-about' });
  for (const r of rows) {
    about.append(el('dt', {}, r.name), el('dd', {}, [
      r.classes, `initiative ${sign(r.initiative)}`, `speed ${r.speed} ft`, ...r.senses,
      r.resistances.length ? `resists ${r.resistances.join(', ')}` : null,
    ].filter(Boolean).join(' · ')));
  }
  panel.append(el('details', { class: 'desk-fold', 'data-keep': 'party:about', 'data-opened': 'false' },
    el('summary', {}, 'Speed, senses and defences'), about));
  // For the DM's desk. The players' Party screen draws this panel too.
  if (packs) panel.append(packsFold(characters));
  return panel;
}

/**
 * What each hero carries, and what each thing does: the DM is asked "what does
 * my cloak do again?" as often as the player wonders. The books are read once,
 * and the fold draws itself again when they have come.
 */
let books = null;
function packsFold(characters) {
  const fold = el('details', { class: 'desk-fold', 'data-keep': 'party:packs', 'data-opened': 'false' },
    el('summary', {}, 'What they carry'));
  const fill = () => {
    fold.querySelector('.party-packs')?.remove();
    const body = el('div', { class: 'party-packs' });
    for (const c of characters) {
      const pack = (c.inventory || []).filter((i) => i?.name);
      const counts = countedWords(c);
      body.append(el('h4', {}, c.name || 'Unnamed', el('small', {}, ` ${fromCopper(toCopper(c.currency || {}))}`)));
      if (!pack.length) { body.append(el('p', { class: 'muted' }, 'Nothing carried.')); continue; }
      body.append(el('ul', { class: 'party-pack' }, pack.map((it, n) => el('li', {},
        el('strong', {}, it.name), (it.qty || 1) > 1 ? ` ×${it.qty}` : '',
        [it.equipped ? 'in use' : null, it.attuned ? 'attuned' : null, counts[it.id], it.rarity, isVeiled(it) ? 'veiled' : null].filter(Boolean)
          .map((w) => el('small', {}, ` ${w}`)),
        aboutItem(`party-pack:${c.id}:${it.id || n}`, it, books)))));
    }
    fold.append(body);
  };
  fill();
  if (!books) smithy().then((b) => { books = b; if (fold.isConnected) fill(); }, () => {});
  return fold;
}
