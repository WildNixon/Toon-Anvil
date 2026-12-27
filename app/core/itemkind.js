/**
 * Which of 32 pictures a thing in a pack or on a shelf gets: its kind, by its
 * name and by what the player can read of it anyway.
 *
 * A thing nobody has named (core/veil.js) goes by its name alone. Its true
 * kind may be nobody's to know, so a "strange ring" is a ring, and what has no
 * telling name is a trinket.
 */
import { isVeiled } from './veil.js';

// The first that fits. What a thing IS comes last in English, so what may stand
// in front ("crossbow bolt", "ring mail", "sword belt") is asked before that.
const BY_NAME = [
  ['shield', /\bshield\b/],
  ['arrows', /\b(arrows?|bolts?|bullets?|needles?|quiver|ammunition|darts?)\b/],
  ['armor-heavy', /\b(ring mail|chain mail|splint|(?<!half )plate( (mail|armou?r))?)\b/],
  ['armor-medium', /\b(chain shirt|scale mail|breastplate|half plate|hide armou?r|scale|mithral|elven chain)\b/],
  ['armor-light', /\b(leather( armou?r)?|padded( armou?r)?)\b(?!worker)/],
  ['tools', /\b(tools?|kit|supplies|utensils|gaming set|crowbar|shovel|grappling hook|block and tackle|spikes|lock|manacles|shackles|magnifying glass|spyglass|hunting trap|ram|ladder|pole|caltrops|glue)\b/],
  ['scroll', /\b(scrolls?|map|parchment|paper|letter|deed|contract)\b(?! case)/],
  ['book', /\b(book|spellbook|tome|manual|journal|ledger|codex|deck)\b/],
  ['potion', /\b(potions?|elixir|philter|antitoxin|poison|acid|alchemist's fire|oil of|dust|solvent|pigments)\b/],
  ['instrument', /\b(instrument|lute|lyre|harp|flute|drum|horn|pipes?|shawm|viol|dulcimer|bagpipes|chime|whistle|bell)\b/],
  ['cloak', /\b(cloak|cape|mantle|wings)\b/],
  ['clothes', /\b(clothes|robes?|costume|boots|slippers|gloves|gauntlets|hat|cap|belt|girdle|bracers|vestments|blanket|goggles|eyes of)\b/],
  ['amulet', /\b(amulet|necklace|medallion|periapt|talisman|brooch|scarab|pendant|holy symbol|locket|circlet|headband|helm(et)?|crown)\b/],
  ['ring', /\bring\b/],
  ['wand', /\bwand\b/],
  ['rod', /\b(rod|scepter|sceptre)\b/],
  ['staff', /\b(staff|quarterstaff|druidic focus)\b/],
  ['crossbow', /\b(crossbow|musket|pistol|blowgun)\b/],
  ['bow', /\b\w*bow\b/],
  ['sling', /\bsling\b/],
  ['dagger', /\b(dagger|knife|sickle|dirk|stiletto)\b/],
  ['greatsword', /\b(greatsword|claymore)\b/],
  ['sword', /\b(sword|\w+sword|scimitar|rapier|sabre|saber|blade|sun blade|defender)\b/],
  ['axe', /\b(axe|\w*axe|halberd|glaive|berserker)\b/],
  ['spear', /\b(spear|javelin|lance|pike|trident|polearm)\b/],
  ['hammer', /\b(hammer|\w*hammer|club|greatclub|mace|maul|flail|morningstar|war pick|whip|thrower|bludgeon)\b/],
  ['pack', /\b(pack|backpack|bag|sack|pouch|haversack|chest|basket|barrel|bedroll|tent|case|\w+'s pack|portable hole)\b/],
  ['rope', /\b(rope|string|chain|net|iron bands)\b/],
  ['lantern', /\b(lantern|lamp|torch|candle|tinderbox|brazier|censer)\b/],
  ['rations', /\b(rations?|food|bread|cheese|meal|bead of nourishment)\b/],
  ['bottle', /\b(bottle|flask|vial|jug|waterskin|oil|ink|perfume|holy water|wine|ale|decanter|pot|bucket)\b/],
];

const BY_KIND = { potion: 'potion', scroll: 'scroll', ring: 'ring', wand: 'wand', rod: 'rod', staff: 'staff', weapon: 'sword' };

const plain = (s) => String(s || '').toLowerCase().replace(/[\u2018\u2019]/g, "'");

export function itemKind(item) {
  const name = plain(item?.name);
  const found = (words) => BY_NAME.find(([, re]) => re.test(words))?.[0];
  // What it is stands before the "of" and outside the brackets: a ring of the ram is a ring.
  const bare = name.replace(/\(.*?\)/g, ' ');
  const byName = found(bare.split(' of ')[0]) || found(bare) || found(name);
  if (byName) return byName;
  // A trade says it with `veiled`, a pack with the veil itself.
  if (isVeiled(item) || item?.veiled) return /\barmou?r\b/.test(name) ? 'armor-medium' : 'trinket';
  const how = plain(item?.category);
  if (/\barmou?r\b/.test(how)) return /heavy/.test(how) ? 'armor-heavy' : /medium/.test(how) ? 'armor-medium' : 'armor-light';
  if (/^shield/.test(how)) return 'shield';
  if (/ranged/.test(how)) return 'bow';
  if (/\barmou?r\b/.test(name) || plain(item?.kind) === 'armor') return 'armor-medium';
  return BY_KIND[plain(item?.kind)] || 'trinket';
}
