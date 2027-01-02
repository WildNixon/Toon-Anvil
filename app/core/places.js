/**
 * Where the screens stand in the menu: five places for a player, six for the DM.
 *
 * A screen keeps its own address, whatever place it is in, so a link in a note
 * from last year still opens it. "dm-screen/talk" is a part of a screen, and
 * what comes after that is for the part itself: "dm-screen/campaign/world".
 * Pure: app.js draws what this says.
 */

const P = (id, label, ...parts) => ({ id, label, parts });

const PLAYER = [
  P('now', 'Now', ['now', 'Now']),
  P('hero', 'Hero', ['sheet', 'Hero']),
  P('pack', 'Pack', ['pack', 'Carried'], ['shop', 'Market']),
  P('story', 'Story', ['chronicle', 'Chronicle'], ['rp', 'Roleplay']),
  P('party', 'Party', ['table', 'Party']),
  // Alone there is no party. The fight tracker of one who plays alone has its place.
  P('combat', 'Combat', ['combat', 'Combat']),
];
/** While the DM's fight is on, the place of Now is the encounter room. Now keeps its address. */
const FIGHT = { ...P('now', 'Fight', ['fight', 'Fight']), pic: 'combat' };
const DM = [
  P('main', 'Main', ['dm-screen/main', 'Main']),
  P('combat', 'Combat', ['dm-screen/combat', 'Combat']),
  P('out', 'Out of combat', ['dm-screen/out', 'Out of combat']),
  P('talk', 'Talk', ['dm-screen/talk', 'Talk']),
  P('campaign', 'Campaign', ['dm-screen/campaign', 'Campaign']),
  P('party', 'Party', ['dm-screen/party', 'Party']),
];
/** What is done between sessions, in one fold of the DM's rail. */
const WORKSHOP = ['dm-prep', 'dm-world', 'dm-book', 'dm-story', 'dm-mechanics', 'dm-setup', 'dm-stage', 'lobby'];
/** Behind the hero's name. */
const BEHIND = ['build', 'lobby', 'settings'];

export const screenIn = (address) => String(address || '').split('/')[0];
export const partIn = (address) => String(address || '').split('/')[1] || null;
/** What stands after the part, for the part to read: "region/reg-salt". */
export const deepIn = (address) => String(address || '').split('/').slice(2).join('/') || null;
/** The Deck was a screen of its own. Its address goes on working, and leads to where it is now. */
export const leadsTo = (address) => (screenIn(address) === 'dm-deck' ? 'dm-screen/campaign/world' : address);

/**
 * The menu for somebody whose screens are `ids`: { places, more }. A place
 * keeps only the parts there are, and one with none is not shown.
 */
export function menuOf(seat, ids) {
  const has = (address) => ids.includes(screenIn(address));
  const places = (seat === 'dm' ? DM : has('fight') ? [FIGHT, ...PLAYER.slice(1)] : PLAYER)
    .map((p) => ({ ...p, parts: p.parts.filter(([a]) => has(a)).map(([address, label]) => ({ address, label })) }))
    .filter((p) => p.parts.length);
  return { places, more: (seat === 'dm' ? WORKSHOP : BEHIND).filter(has) };
}

/** The place an open screen is in, or null: Build and Settings are in none. */
export function placeOf(places, mode, part = null) {
  const at = (p) => p.parts.some(({ address }) => screenIn(address) === mode && (!partIn(address) || partIn(address) === part));
  // The Stage is the fight of Combat with the party beside it, for a large screen. Its button is in the Workshop.
  if (mode === 'now' || mode === 'fight') return places.find((p) => p.id === 'now') || null;
  if (mode === 'dm-stage') return places.find((p) => p.id === 'combat') || null;
  if (mode === 'dm-deck') return places.find((p) => p.id === 'campaign') || null;
  return places.find(at) || null;
}
