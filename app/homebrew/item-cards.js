/**
 * Magic items written the way a card or a book prints them: a name, a line that
 * says what it is, and its words. Often in capitals, often several in a row, and
 * a long one goes on on a second card.
 *
 * reader.js tells a heading by its looks, and "WONDROUS ITEM, RARE" looks like
 * one. Here the line under the name is what is looked for, so capitals and
 * broken lines do not matter.
 */

const RARITY = '(?:very rare|uncommon|common|rare|legendary|artifact|unique|(?:rarity )?varies|rarity (?:varies|by [a-z ]+))';
const THING = '(?:wondrous item|weapon|armou?r|ring|potion|rod|staff|wand|scroll|shield|ammunition|instrument|adventuring gear|tattoo)';
/** "WEAPON (LONGBOW), RARE (REQUIRES ATTUNEMENT)", also with the rarity first. */
export const TYPE_LINE = new RegExp(`^\\W{0,3}(?:${THING}\\s*(?:\\([^)]{0,90}\\)\\s*,?|,)\\s*${RARITY}\\b[^.]{0,110}|${RARITY}\\s+${THING}\\b(?:\\s*\\([^)]*\\))*)\\W{0,3}$`, 'i');

const FOOTER = /^(?:card\s*)?\d\s*\/\s*\d$/i;
const SMALL = new Set(['of', 'the', 'and', 'a', 'an', 'in', 'to', 'with', 'for', 'or', 'on']);
const shouting = (s) => /\p{Lu}{2}/u.test(s) && s === s.toUpperCase();
/** "FABLE'S END" -> "Fable's End". What is not all capitals is left alone. */
export const unshout = (s) => (!shouting(s) ? s : s.toLowerCase().split(' ')
  .map((w, i) => (i && SMALL.has(w) ? w : w.replace(/(^|[-(&])(\p{L})/gu, (_, a, b) => a + b.toUpperCase()))).join(' '));

/** The lines of a paragraph that a card's width broke, together again. */
function paragraphs(lines) {
  const out = [];
  let open = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (!line || FOOTER.test(line)) { open = false; continue; }
    // A row of a table, a point of a list and a note stand by themselves.
    // So does what comes after the last "(3 charges)" of a list of spells.
    const alone = /^(?:[\u2022*-]\s|\*)|\s\|\s|\t| {3,}/.test(raw.trim());
    if (open && /\bcharges?\)$/i.test(out.at(-1)) && /^\p{Lu}/u.test(line)) open = false;
    if (open && !alone) out[out.length - 1] = out.at(-1).replace(/(\p{L})-$/u, '$1-') + (/\p{L}-$/u.test(out.at(-1)) ? '' : ' ') + line;
    else out.push(line);
    open = !alone && !(/[.!?:]["\u201d)]?$/.test(line) || (line.length < 26 && !/^\p{Ll}/u.test(line) && !/[,;]$/.test(line)));
  }
  return out;
}

/**
 * The item cards in a text: {cards: [{name, typeLine, body}], before}, `before`
 * being what stands above the first. None when it is no such text, or when a
 * stat block or a spell is among it: the general reader tells those apart.
 */
export function cardsIn(source) {
  const text = String(source || '').replace(/\r\n?/g, '\n');
  const lines = text.split('\n');
  if (/^\s*(?:casting time|hit points|armou?r class)\b/im.test(text)) return { cards: [], before: text };
  const at = [];
  for (let i = 1; i < lines.length; i += 1) {
    if (!TYPE_LINE.test(lines[i].trim())) continue;
    let up = i - 1;
    while (up >= 0 && !lines[up].trim()) up -= 1;
    const name = lines[up]?.trim().replace(/^#+\s*|^\W+(?=\w)|\*+$/g, '') || '';
    if (up < 0 || i - up > 3 || name.length > 60 || /[.;,]$/.test(name) || TYPE_LINE.test(name)) continue;
    at.push({ up, i, name });
  }
  const cards = [];
  at.forEach((x, k) => {
    const body = paragraphs(lines.slice(x.i + 1, at[k + 1]?.up ?? lines.length));
    const one = { name: unshout(x.name), typeLine: lines[x.i].trim(), body };
    const first = cards.find((c) => c.name.toLowerCase() === one.name.toLowerCase());
    if (!first) { cards.push(one); return; }
    // The second card of one item: its words go on where the first stopped.
    if (first.body.length && !/[.!?:"\u201d)]$/.test(first.body.at(-1))) first.body[first.body.length - 1] += ` ${body.shift() || ''}`;
    first.body.push(...body);
  });
  return { cards, before: at.length ? lines.slice(0, at[0].up).join('\n').trim() : text };
}
