/**
 * What the DM is showing you: the chart board, from the player's side.
 *
 * The server sends a player only the entries the DM has shown, with nothing
 * of the rest, and the charts are drawn from what this seat may already read.
 * So there is nothing here to hide, and nothing shown means no section.
 */

import { el, getState } from '../../core/store.js';
import * as session from '../../core/session.js';
import { boardOf, buildMetric } from '../../core/chartdata.js';
import { draw as chart } from '../../ui/charts/index.js';

/** Every hero a player at this table has taken. */
export function claimedIds() {
  return new Set((session.current()?.profiles || []).flatMap((p) => p.characterIds || []));
}

/**
 * The heroes a chart is about: those somebody plays, and those with something
 * on the record. The rest of the shelf would be a row of zeros each. With no
 * table and no record that is everybody, and `also` names more.
 */
export function chartHeroes(characters, events, also = [], hpOf = null) {
  const claimed = claimedIds();
  const told = new Set(events.map((e) => e.characterId));
  const add = new Set(also);
  const some = characters.filter((c) => claimed.has(c.id) || told.has(c.id) || add.has(c.id));
  return (some.length ? some : characters).map((c) => ({
    id: c.id, name: c.name || 'Unnamed', colour: session.colourOf(c.id), hp: hpOf?.(c) || c.hp,
  }));
}

/**
 * Charts side by side, from [id, built]. With a big party a column apiece is
 * a tall stack beside an empty space, so that chart takes the whole row.
 */
export function chartWall(list) {
  return el('div', { class: 'chart-wall' }, list.map(([id, b]) => {
    const fig = chart(b, { id });
    if (b.groups?.length >= 6 && !b.ordered) fig.classList.add('is-wide');
    return fig;
  }));
}

/** The section, or null with nothing on the board. */
export function boardPanel({ campaign, events, hpOf }) {
  const board = boardOf(campaign, { seat: 'player' });
  if (!board.length) return null;
  const named = board.flatMap((e) => (Array.isArray(e.who) ? e.who : []));
  const mine = events.filter((e) => e.campaignId === campaign.id);
  const heroes = chartHeroes(getState().characters || [], mine, named, hpOf);
  const now = Date.now();
  const built = board.map((entry) => [entry.id, buildMetric(entry.metric, events, {
    ...entry, campaign, heroes, seat: 'player', now,
  })]);
  const panel = el('section', { class: 'panel rivets shown-board', 'data-board': '' });
  // What it says, so a push that changes none of it leaves it alone.
  panel.says = JSON.stringify(built);
  panel.append(el('h3', {}, 'What the DM is showing you'),
    chartWall(built.map(([id, b]) => [`board:${id}`, b])));
  return panel;
}
