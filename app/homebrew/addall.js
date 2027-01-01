/**
 * "Add all to the library": everything one read book holds, kept in one press.
 *
 * What has a review is kept as its review would show it, with the rules that are
 * ticked there. A subclass that "Balance all" has changed numbers for is kept with
 * those, and its own numbers stay beside them. Nothing that is here already is
 * written over, and what needs a person is named with the reason.
 *
 * The screen is homebrew-ui.js, which hands over what it does for one alone.
 */

/** A whole class first: its subclasses can only be kept once it is here. */
export const ORDER = ['class', 'species', 'background', 'feat', 'subclass', 'spell', 'monster', 'magic_item'];
export const NAMES = {
  class: ['class', 'classes'], species: ['species', 'species'], background: ['background', 'backgrounds'], feat: ['feat', 'feats'],
  subclass: ['subclass', 'subclasses'], spell: ['spell', 'spells'], monster: ['monster', 'monsters'], magic_item: ['magic item', 'magic items'],
};

/** How many things of a book this would look at. `doc` is its row in the listing of the server. */
export const countOf = (doc) => ORDER.reduce((n, k) => n + (k === 'subclass' ? doc?.subclasses?.length || 0 : doc?.other?.[k]?.length || 0), 0);

/**
 * Keep all of `kinds`: { kind: [thing] }. `keep[kind](thing)` answers 'new', 'balanced', 'here' or 'rules' (the rules have one of that name), or throws in words;
 * an error with `lost` says that no answer came, and ends it there. For one that was kept and has something to say it answers
 * { did, read, look }: `read` that a machine read its numbers, `look` what somebody has to see to, in words.
 * → { kept: { kind: n }, balanced, here, rules, read, left: [{ name, kind, why }], lost, untried, there }
 * `there` is what is in the library now, as 'kind|name'.
 */
export async function addAll(kinds, keep, step = () => {}) {
  const out = { kept: {}, balanced: 0, here: 0, rules: 0, read: 0, left: [], lost: false, untried: 0, there: [] };
  const all = ORDER.filter((k) => keep[k]).flatMap((kind) => (kinds[kind] || []).map((thing) => ({ kind, thing })));
  for (const [i, { kind, thing }] of all.entries()) {
    step(i, all.length);
    const name = thing.name || thing.title || 'One without a name';
    try {
      const said = await keep[kind](thing); // eslint-disable-line no-await-in-loop
      const { did, read, look } = typeof said === 'string' ? { did: said } : said;
      if (did === 'here' || did === 'rules') out[did] += 1;
      else { out.kept[kind] = (out.kept[kind] || 0) + 1; if (did === 'balanced') out.balanced += 1; }
      if (did !== 'rules') out.there.push(`${kind}|${name}`);
      if (read) out.read += 1;
      if (look) out.left.push({ name, kind, why: look });
    } catch (err) {
      if (err.lost) { out.lost = true; out.untried = all.length - i; break; }
      out.left.push({ name, kind, why: err.message });
    }
  }
  return out;
}

const many = (n, [one, more]) => `${n} ${n === 1 ? one : more}`;
const listed = (l) => (l.length < 2 ? l.join('') : `${l.slice(0, -1).join(', ')} and ${l.at(-1)}`);

/** What came of it, in sentences. */
export function saysOf({ kept, balanced, here, rules, read, left, lost, untried }) {
  const parts = ORDER.filter((k) => kept[k]).map((k) => many(kept[k], NAMES[k]));
  return [parts.length ? `Added: ${listed(parts)}.` : 'Nothing new was added.',
    balanced ? `${many(balanced, NAMES.subclass)} ${balanced === 1 ? 'has' : 'have'} the balanced numbers.` : '',
    read ? `The app read the numbers of ${many(read, NAMES.spell)} out of ${read === 1 ? 'its' : 'their'} words. Look ${read === 1 ? 'it' : 'them'} over in World, "Spells", where ${read === 1 ? 'it is' : 'they are'} marked.` : '',
    here ? `${here} ${here === 1 ? 'was' : 'were'} here already and stayed as ${here === 1 ? 'it is' : 'they are'}.` : '',
    rules ? `${rules} ${rules === 1 ? 'has the name of something' : 'have the names of things'} in the rules, and the app keeps its own.` : '',
    lost ? `Then the server stopped answering, and ${untried} ${untried === 1 ? 'was' : 'were'} not tried. Press it again: nothing is taken twice.` : '',
    left.length ? `${left.length} ${left.length === 1 ? 'needs' : 'need'} you.` : ''].filter(Boolean).join(' ');
}
