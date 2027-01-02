/**
 * READ ALOUD - words of a book that speak to the players, where the frame round
 * them was lost when it was read: straight under a heading, to "you", in the
 * present. It is only ever offered. The DM presses, in the review of a book
 * (modes/dm/adventure.js) or on a page of it (modes/dm/adventure-pages.js).
 */

const str = (x) => (typeof x === 'string' ? x : '');

const TO_YOU = /\byou(?:r|rself|rselves)?\b/i;
// Words that speak to the DM, or of the rules. Whoever reads these aloud has read too far.
const TO_THE_DM = new RegExp(['\\b(?:characters?|players?|party|heroes|adventurers?|dungeon master|DM|GM|NPCs?|DC|CR|XP|AC)\\b', '\\bif you\\b', '\\bsee (?:the|chapter|page|appendix|area)\\b',
  '\\b(?:saving throw|ability check|hit points?|bonus action|initiative|advantage|disadvantage|stat block|encounter|adventure|campaign|chapter|section|session)\\b', '\\b\\d*d\\d+\\b',
  '\\byou (?:may|might|should|must|need|want|decide|choose|are free|have (?:the )?options?|could)\\b', '\\byou can (?!(?:\\w+ly )?(?:see|hear|smell|feel|taste|make out)\\b)', '\\byou (?:were|had|saw|went|heard|came|felt)\\b'].join('|'), 'i');

const spoken = (p) => {
  const words = p.split(/\s+/).length;
  return words >= 9 && words <= 170 && TO_YOU.test(p) && !TO_THE_DM.test(p) && !/^[|#>-]|^\d+\./.test(p.trim());
};

/** The start of a text that sounds like it: { aloud, rest }, or null. At most four paragraphs. */
export function spokenStart(text) {
  const all = str(text).split(/\n{2,}/);
  let n = 0;
  while (n < 4 && n < all.length && spoken(all[n])) n += 1;
  return n ? { aloud: all.slice(0, n).join('\n\n'), rest: all.slice(n).join('\n\n').trim() } : null;
}

/** Of the blocks of a part in the review: what can be read aloud in the first of them, or null. */
export const offerIn = (row) => (row.blocks[0]?.kind === 'text' && !row.blocks[0].title ? spokenStart(row.blocks[0].text) : null);
/** That part with its frame round it. Changes the row, and says so on it (`aloud`), which is kept with the book. */
export function frameIt(row) {
  const got = offerIn(row);
  if (!got) return false;
  row.blocks = [{ kind: 'read', title: '', text: got.aloud }, ...(got.rest ? [{ kind: 'text', title: '', text: got.rest }] : []), ...row.blocks.slice(1)];
  row.aloud = true;
  return true;
}
/** And without it again. */
export function unframe(row) {
  if (!row.aloud || row.blocks[0]?.kind !== 'read') return;
  const [first, next, ...more] = row.blocks;
  row.blocks = next?.kind === 'text' && !next.title ? [{ ...next, text: `${first.text}\n\n${next.text}` }, ...more] : [{ kind: 'text', title: '', text: first.text }, ...row.blocks.slice(1)];
  row.aloud = false;
}

/** The same of a page: the parts of it in a new list, or null. Only where its first part is plain text. */
export function framedParts(parts, id) {
  const [first, ...more] = Array.isArray(parts) ? parts : [];
  const got = first && !first.as && first.who === 'dm' ? spokenStart(first.text) : null;
  return got ? { aloud: got.aloud, parts: [{ ...first, text: got.aloud, as: 'read' }, ...(got.rest ? [{ id, text: got.rest, who: 'dm' }] : []), ...more] } : null;
}
