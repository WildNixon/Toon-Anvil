/**
 * The fixed pixel art of the player's screens. It ships with the app: nobody
 * at the table draws it, and it needs no key and no network.
 *
 * art(set, name, size) gives a picture, or null when there is none of that
 * name: a class of the table's own or an unknown thing then looks as it did.
 * It is null at the DM's desk as well, which has no decoration by design.
 * `size` is the wished width in CSS px, brought to a whole multiple of what was
 * drawn, because anything between blurs. A word always stands beside it.
 *
 * A thing nobody has named yet: ask core/itemkind.js, never the true record.
 */
import { TIERS, TIER_NAMES } from '../core/deeds.js';
import { el } from '../core/store.js';
import { itemKind } from '../core/itemkind.js';

const words = (s) => s.split(' ');
/** set -> [width, height, the names]. tests/test_art.py holds it to the files. */
export const ART = {
  class: [32, 32, words('barbarian bard cleric druid fighter monk paladin ranger rogue sorcerer warlock wizard')],
  items: [32, 32, words('amulet armor-heavy armor-light armor-medium arrows axe book bottle bow cloak clothes crossbow dagger greatsword hammer instrument lantern pack potion rations ring rod rope scroll shield sling spear staff sword tools trinket wand')],
  moments: [112, 56, words('back-up down level-up long-rest session-begins short-rest')],
  lands: [176, 48, words('arctic coast desert forest graveyard mountain planes swamp town underground')],
  fights: [384, 256, words('hall swamp town')],
  empty: [80, 60, words('empty-pack no-hero no-party no-record no-shop no-spells no-words nobody-met')],
  shops: [176, 48, words('alchemist arcane general smith')],
  first: [176, 96, words('hero-door waiting welcome')],
  conditions: [32, 32, words('blinded charmed deafened exhaustion frightened grappled incapacitated invisible paralyzed petrified poisoned prone restrained stunned unconscious')],
  schools: [32, 32, words('abjuration conjuration divination enchantment evocation illusion necromancy transmutation')],
  deeds: [32, 32, words('book boot campfire chest coins crown die dragon hands heart key moon mountain scroll shield skull star sword')],
  cards: [32, 32, words('check item letter level note save talk trade turn word')],
  species: [48, 48, words('dragonborn dwarf elf gnome goliath halfling human orc tiefling').flatMap((s) => [`${s}-female`, `${s}-male`])],
  backgrounds: [32, 32, words('acolyte criminal sage soldier')],
  coins: [16, 16, words('copper electrum gold platinum silver')],
  rolls: [32, 32, words('inspiration natural-1 natural-20')],
  pins: [16, 16, words('faction party person place quest')],
};

const atTheDesk = () => document.documentElement.dataset.seat === 'dm';

export function art(set, name, size = 0) {
  const [w, h, names] = ART[set] || [];
  if (!names?.includes(name) || atTheDesk()) return null;
  const times = Math.max(1, Math.round((size || w) / w));
  return el('img', { class: 'pixel-art', src: `./assets/art/${set}/${name}.png`, width: w * times, height: h * times,
    alt: '', 'aria-hidden': 'true', decoding: 'async', draggable: 'false' });
}

/** The picture the DM had drawn for a piece of homebrew, or null. It is kept in the record, and only a picture: a file from elsewhere can name no address. */
export function ownPicture(record, size = 64) {
  return /^data:image\/(?:png|jpeg|webp|gif);base64,[\w+/=]+$/.test(record?.picture || '')
    ? el('img', { class: 'own-picture', src: record.picture, width: size, height: size, alt: '', decoding: 'async', draggable: 'false' }) : null;
}

/** A wide one, cut at both ends where the screen is narrower than it. */
export function scene(set, name) {
  const [w] = ART[set] || [];
  const picture = art(set, name, w * 2);
  return picture && el('div', { class: `art-scene is-${set}`, 'aria-hidden': 'true' }, picture);
}

export const itemArt = (item, size = 32) => art('items', itemKind(item), size);
/** "Exhaustion 2" is exhaustion. */
export const conditionArt = (name) => art('conditions', String(name).toLowerCase().replace(/[^a-z].*$/, ''));

// The app's own words for a land, a coin and a pin, and the picture of each.
const LANDS = { underdark: 'underground', cave: 'underground', urban: 'town', grave: 'graveyard', planar: 'planes' };
export const landScene = (terrain) => scene('lands', LANDS[terrain] || terrain);
/** Where a fight can be, as the DM picks it, and what it is called. With none picked it is in the land of the region. */
export const FIGHT_PLACES = { forest: 'Forest', swamp: 'Swamp', town: 'Town', mountain: 'Mountains', coast: 'Coast', desert: 'Desert', arctic: 'Snow and ice',
  graveyard: 'Graveyard', underground: 'Underground', planes: 'Another plane', hall: 'Dungeon hall' };
/** Behind a fight: the large picture where there is one, or the strip of that land. `place` is from the DM's own page, and may be of a newer app. */
export function fightScene(place, terrain) {
  for (const name of [Object.hasOwn(FIGHT_PLACES, place || '') ? place : null, LANDS[terrain] || terrain, 'forest']) {
    const picture = name && (scene('fights', name) || scene('lands', name));
    if (picture) return picture;
  }
  return null;
}
const COINS = { pp: 'platinum', gp: 'gold', ep: 'electrum', sp: 'silver', cp: 'copper' };
export const coinArt = (coin) => art('coins', COINS[coin]);
const PINS = { location: 'place', npc: 'person', faction: 'faction', quest: 'quest', party: 'party' };
export const pinArt = (kind) => art('pins', PINS[kind] || 'place', 32);
const DEEDS = { natural_twenty: 'die', natural_one: 'skull', first_blood: 'sword', slayer: 'dragon', scourge: 'dragon', twice_blessed: 'die', back_from_the_brink: 'heart',
  stood_back_up: 'hands', nine_lives: 'heart', took_a_beating: 'shield', carved_from_stone: 'shield', quick_draw: 'boot', first_spell: 'star', spellslinger: 'star', storm_of_spells: 'star', a_new_chapter: 'book',
  seasoned: 'mountain', legend_in_the_making: 'crown', living_legend: 'crown', well_rested: 'moon', word_kept: 'key', job_done: 'chest', trusted_hand: 'chest', well_met: 'hands',
  first_bargain: 'coins', chronicler: 'scroll', regular: 'campfire', pillar_of_the_table: 'campfire' };
export const deedArt = (id, size = 64) => art('deeds', DEEDS[id], size);
/** How hard a deed is to come by: its word, and as many of five stones set as it is hard. */
export function deedBadge(tier) {
  const n = TIERS.indexOf(tier) + 1;
  return n ? el('span', { class: `deed-badge is-${tier}` },
    el('span', { class: 'deed-stones', 'aria-hidden': 'true' }, TIERS.map((_, i) => el('i', { class: i < n ? 'is-set' : '' }))), TIER_NAMES[tier]) : null;
}
