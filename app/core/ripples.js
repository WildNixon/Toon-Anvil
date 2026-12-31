/**
 * RIPPLES - what a change of one faction's standing does to those tied to it.
 *
 *   campaign.ripples = [{ id: '<from>><to>', from, to, moved }]
 *
 * Nothing moves by itself. `moved` is how far the first has gone since the DM
 * last answered for the second, and the Deck asks: "Harbour Watch is tied to
 * it. Do it?" It is kept on the campaign, in the same save as the standing, so
 * two DM screens cannot both do it: the second is refused, reads the record
 * and finds the line gone.
 *
 * ONE HOP. What the DM accepts does not ripple on: the change that does it is
 * marked, and rippling() hands a marked change back as it is.
 *
 * PLAYERS are never sent a line of it (redact_campaign in tools/table.py). It
 * names factions, and ties between them, that they may not know of.
 *
 * Nothing is imported: this file is on every first screen.
 */

// A friend follows a quarter of the way, a dear friend half, an enemy the other way.
const PART = 4;

const list = (x) => (Array.isArray(x) ? x : []);
const held = (n, most) => Math.min(most, Math.max(-most, n));
/** A standing as it counts: a number, whole and held. Text is none, whatever stands in it. */
const stand = (f) => (typeof f?.standing === 'number' && Number.isFinite(f.standing)
  ? held(Math.round(f.standing), 10) + 0 : 0);
const factionsOf = (campaign) => list(campaign?.factions).filter((f) => f && typeof f.id === 'string');
const linesOf = (campaign) => list(campaign?.ripples).filter((r) => r && typeof r === 'object'
  && typeof r.from === 'string' && typeof r.to === 'string' && Number.isFinite(r.moved));

/** A change of the campaign: one standing set, and held. A faction that is gone is no change. */
export const standAt = (id, value) => (campaign) => {
  const f = factionsOf(campaign).find((x) => x.id === id);
  if (f) f.standing = stand({ standing: value });
  return campaign;
};

/** What the ties between two factions come to, -2 to 2, on whichever of them each was written. */
export function pullOf(campaign, a, b) {
  const feelings = (from, to) => factionsOf(campaign).filter((f) => f.id === from).flatMap((f) => list(f.ties))
    .filter((t) => t?.to?.kind === 'factions' && t.to.id === to)
    .map((t) => held(Math.round(Number(t.feeling)) || 0, 2));
  return a === b ? 0 : held([...feelings(a, b), ...feelings(b, a)].reduce((sum, n) => sum + n, 0), 2);
}

const answers = new WeakSet();   // the changes that are an answer, and ripple no further

/**
 * The same change, which also writes down what it ripples to. changeCampaign()
 * passes every change through here, so no screen can forget to.
 */
export const rippling = (change) => (answers.has(change) ? change : (campaign) => {
  // `change` may change the campaign it is given, so what was is read first.
  const was = new Map(factionsOf(campaign).map((f) => [f.id, stand(f)]));
  const next = change(campaign) ?? campaign;
  const now = factionsOf(next);
  const lines = new Map(linesOf(next).map((r) => [`${r.from}>${r.to}`, r]));
  for (const f of now) {
    const delta = was.has(f.id) ? stand(f) - was.get(f.id) : 0;
    for (const other of delta ? now : []) {
      const id = `${f.id}>${other.id}`;
      if (!pullOf(next, f.id, other.id)) continue;
      lines.set(id, { id, from: f.id, to: other.id, moved: (lines.get(id)?.moved || 0) + delta });
    }
  }
  const here = new Set(now.map((f) => f.id));
  const ripples = [...lines.values()].filter((r) => r.moved && here.has(r.from) && here.has(r.to));
  // A campaign with none is left without the field, and so is saved as it was.
  return ripples.length || next.ripples ? { ...next, ripples } : next;
});

/**
 * What to ask the DM now: [{ id, from, to, moved, by, value }], where `by` is
 * how far the second would really go and `value` where it would stand. A line
 * that comes to nothing yet is kept, and not here.
 */
export function ripplesOf(campaign) {
  const at = new Map(factionsOf(campaign).map((f) => [f.id, stand(f)]));
  return linesOf(campaign).filter((r) => at.has(r.from) && at.has(r.to)).map((r) => {
    const value = held(at.get(r.to) + Math.trunc((r.moved * pullOf(campaign, r.from, r.to)) / PART), 10);
    return { id: `${r.from}>${r.to}`, from: r.from, to: r.to, moved: r.moved, by: value - at.get(r.to), value };
  }).filter((r) => r.by);
}

/**
 * The DM's answer to one line. `by` is what they were shown: when it is
 * another by now, a yes does nothing. A no takes the line away whatever it
 * says. Give `change` to changeCampaign() itself; wrapped in another function
 * it would ripple. Then `done()` is { factionId, value }, or null when nothing
 * was done.
 */
export function answering(id, by, yes) {
  let did = null;
  const change = (campaign) => {
    did = null;                 // it may run more than once, and the last time counts
    const line = ripplesOf(campaign).find((r) => r.id === id);
    if (!line || (yes && line.by !== by)) return campaign;
    did = { factionId: line.to, value: yes ? line.value : line.value - line.by };
    const next = { ...campaign, ripples: linesOf(campaign).filter((r) => `${r.from}>${r.to}` !== id) };
    return yes ? standAt(line.to, line.value)(next) : next;
  };
  answers.add(change);
  return { change, done: () => did };
}
