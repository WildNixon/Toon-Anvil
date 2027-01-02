/**
 * What comes to a player, and in which order. Pure: ui/cards.js draws it.
 *
 * A card is { id, kind, title, text, yes, no, more }. One is up at a time. A
 * save or a check comes up at once, for the whole table waits for it. Anything
 * else waits while it is your turn. "Later" puts a card at the back; it is not
 * gone, and the number says how many there are. Several of one kind that only
 * tell something make one card.
 */

export const KINDS = {
  save: { now: true },
  check: { now: true },
  // Behind a save: the save is in that fight.
  turn: { now: true, second: true },
  fight: { now: true, second: true },
  trade: {},
  letter: {},
  note: { together: (n) => `${n} things from the DM` },
  item: { together: (n) => `${n} things for your pack` },
  level: {},
  hero: {},
  seat: {},
  talk: {},
  word: { together: (n) => `${n} words for you` },
};
export const isUrgent = (card) => KINDS[card.kind]?.now === true;
const rank = (card) => (!isUrgent(card) ? 0 : KINDS[card.kind].second ? 1 : 2);

/** Put a card in, or its newer self in its place. */
export function put(cards, card) {
  const at = cards.findIndex((c) => c.id === card.id);
  if (at < 0) return [...cards, { late: 0, ...card }];
  return cards.map((c, i) => (i === at ? { ...c, ...card } : c));
}
export const drop = (cards, id) => cards.filter((c) => c.id !== id);
/** To the back of the stack. */
export function later(cards, id) {
  const back = Math.max(0, ...cards.map((c) => c.late || 0)) + 1;
  return cards.map((c) => (c.id === id ? { ...c, late: back } : c));
}

/**
 * { up, waiting }: the card that is up, or null, and how many wait behind it.
 * `myTurn` holds back what can wait. `asked` is true when somebody pressed the
 * number: then what was put off, or held back, comes up all the same.
 */
export function stack(cards, { myTurn = false, asked = false } = {}) {
  // The number pressed under a card that is up puts that one behind the others, also when it is urgent.
  const order = [...cards].sort((a, b) => (asked ? Boolean(a.late) - Boolean(b.late) : 0) || rank(b) - rank(a) || (a.late || 0) - (b.late || 0));
  const may = order.filter((c) => asked || isUrgent(c) && !c.late || !myTurn && !c.late);
  const first = may[0];
  if (!first) return { up: null, waiting: cards.length };
  const say = KINDS[first.kind]?.together;
  const same = say ? may.filter((c) => c.kind === first.kind) : [first];
  const up = same.length < 2 ? { ...first, ids: [first.id] }
    : { ...same.at(-1), ids: same.map((c) => c.id), title: say(same.length), lines: same.map((c) => [c.title, c.text].filter(Boolean).join(': ')) };
  return { up, waiting: cards.length - up.ids.length };
}
