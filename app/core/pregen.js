/**
 * Quick party - ready heroes forged from the SRD.
 *
 * Fifteen taps per phone to build a character is the couch's death. This
 * module forges table-grade level-1 characters in one tap: recipes are DATA
 * (class, species, background, ability priority, skill picks, kit, spells,
 * names), and forgeParty() turns them into records that are born complete -
 * species, background, origin feat and ability bonuses chosen - because a
 * hero's identity FREEZES the moment a player claims a seat, and a choice
 * once made cannot be taken back at the table.
 *
 * Deterministic on purpose: same seed, same party, byte for byte. The gym
 * relies on it, and "reroll the party" is just a new seed.
 *
 * Deliberately NOT modelled: levels above 1.
 * Every id below is validated against the loaded compendium at forge time -
 * a renamed SRD item drops out of the kit rather than shipping a ghost.
 */

import { seededRng } from './rng.js';
import { backgroundGifts } from './feats.js';
import { STANDARD_ARRAY, abilityMod } from './rules2024.js';

/**
 * Eight archetypes. `skills` are the CLASS choices (the background adds its
 * own two on top, and a human's or an elf's own is among `choices`);
 * `bonuses` come from the background's three listed abilities, 2024-style
 * (+2/+1). The background's feat follows from the background, so `magic` only
 * says which spells Magic Initiate brings. `choices` answers the rest of what
 * the rules ask, and `practised` the weapon masteries, which a rest may change. Names are authored here - original, short,
 * shoutable across a couch.
 */
export const RECIPES = [
  {
    id: 'vanguard', label: 'Vanguard', classId: 'fighter',
    speciesId: 'human', backgroundId: 'soldier',
    priority: ['str', 'con', 'dex', 'wis', 'cha', 'int'],
    bonuses: { str: 2, con: 1 },
    choices: { 'species:skillful': 'survival', 'feat:species': 'alert', 'fighting-style-fighter': 'defense', 'tool-background-soldier': 'dice' },
    practised: ['greatsword', 'longbow', 'javelin'],
    skills: ['Perception', 'Insight'],
    kit: { weapon: 'Greatsword', armor: 'Chain Mail' },
    spells: null,
    names: ['Berrick', 'Maren', 'Aldous', 'Petra', 'Corvin', 'Sable', 'Odo', 'Wren'],
  },
  {
    id: 'arcanist', label: 'Arcanist', classId: 'wizard',
    choices: { 'elven-lineage': 'high-elf', 'species:keen-senses': 'perception' },
    speciesId: 'elf', backgroundId: 'sage',
    priority: ['int', 'con', 'dex', 'wis', 'cha', 'str'],
    bonuses: { int: 2, con: 1 },
    skills: ['Investigation', 'Insight'],
    magic: { ability: 'int', cantrips: ['Minor Illusion', 'Ray of Frost'], spell: 'Mage Armor' },
    kit: { weapon: 'Quarterstaff' },
    spells: {
      prepared: ['magic-missile', 'shield', 'sleep', 'thunderwave'],
      known: ['fire-bolt', 'light', 'mage-hand'],
    },
    names: ['Illyra', 'Thessaly', 'Vael', 'Quenneth', 'Sorel', 'Ariq', 'Nyx', 'Fenwick'],
  },
  {
    id: 'warpriest', label: 'Warpriest', classId: 'cleric',
    choices: { 'divine-order': 'protector' },
    speciesId: 'dwarf', backgroundId: 'acolyte',
    priority: ['wis', 'con', 'str', 'dex', 'cha', 'int'],
    bonuses: { wis: 2, cha: 1 },
    skills: ['Medicine', 'Persuasion'],
    magic: { ability: 'wis', cantrips: ['Light', 'Spare the Dying'], spell: 'Shield of Faith' },
    kit: { weapon: 'Mace', armor: 'Chain Shirt', shield: true },
    spells: {
      prepared: ['cure-wounds', 'bless', 'guiding-bolt', 'healing-word'],
      known: ['sacred-flame', 'guidance', 'thaumaturgy'],
    },
    names: ['Brunna', 'Kordan', 'Eska', 'Tormund', 'Hildy', 'Varga', 'Ozren', 'Mabel'],
  },
  {
    id: 'shadow', label: 'Shadow', classId: 'rogue',
    choices: { 'expertise-rogue-1': 'stealth', 'expertise-rogue-2': 'perception', 'language-rogue': 'halfling' },
    practised: ['shortsword', 'dagger'],
    speciesId: 'halfling', backgroundId: 'criminal',
    priority: ['dex', 'con', 'int', 'wis', 'cha', 'str'],
    bonuses: { dex: 2, con: 1 },
    skills: ['Acrobatics', 'Perception', 'Deception', 'Investigation'],
    kit: { weapon: 'Shortsword', armor: 'Leather Armor' },
    spells: null,
    names: ['Pip', 'Marlow', 'Tansy', 'Quill', 'Nim', 'Cricket', 'Dodge', 'Vesper'],
  },
  {
    id: 'berserker', label: 'Berserker', classId: 'barbarian',
    choices: { 'giant-ancestry': 'stone', 'tool-background-soldier': 'three-dragon-ante' },
    practised: ['greataxe', 'handaxe'],
    speciesId: 'goliath', backgroundId: 'soldier',
    priority: ['str', 'con', 'dex', 'wis', 'cha', 'int'],
    bonuses: { str: 2, con: 1 },
    skills: ['Perception', 'Survival'],
    kit: { weapon: 'Greataxe' },
    spells: null,
    names: ['Kavva', 'Ruun', 'Thokk', 'Ilga', 'Bront', 'Ymber', 'Skala', 'Dorn'],
  },
  {
    id: 'skald', label: 'Skald', classId: 'bard',
    choices: { 'fiendish-legacy': 'infernal', 'tool-bard-1': 'lute', 'tool-bard-2': 'flute', 'tool-bard-3': 'drum' },
    speciesId: 'tiefling', backgroundId: 'acolyte',
    priority: ['cha', 'dex', 'con', 'wis', 'int', 'str'],
    bonuses: { cha: 2, wis: 1 },
    skills: ['Persuasion', 'Performance', 'Deception'],
    magic: { ability: 'cha', cantrips: ['Guidance', 'Sacred Flame'], spell: 'Bless' },
    kit: { weapon: 'Rapier', armor: 'Leather Armor' },
    spells: {
      prepared: ['healing-word', 'charm-person', 'heroism', 'dissonant-whispers'],
      known: ['vicious-mockery', 'minor-illusion'],
    },
    names: ['Lyric', 'Damaia', 'Orin', 'Calliope', 'Zevran', 'Melody', 'Aris', 'Faye'],
  },
  {
    id: 'warden', label: 'Warden', classId: 'ranger',
    choices: { 'tool-background-soldier': 'dragonchess' },
    practised: ['longbow', 'shortsword'],
    speciesId: 'orc', backgroundId: 'soldier',
    priority: ['dex', 'wis', 'con', 'str', 'int', 'cha'],
    bonuses: { dex: 2, con: 1 },
    skills: ['Perception', 'Stealth', 'Survival'],
    kit: { weapon: 'Longbow', armor: 'Leather Armor' },
    spells: { prepared: ['hunter-s-mark', 'cure-wounds', 'goodberry'], known: [] },
    names: ['Karga', 'Fenn', 'Ashvale', 'Rook', 'Senna', 'Grosh', 'Talia', 'Vorn'],
  },
  {
    id: 'crusader', label: 'Crusader', classId: 'paladin',
    choices: { 'draconic-ancestry': 'gold', 'tool-background-soldier': 'playing-cards' },
    practised: ['longsword', 'javelin'],
    speciesId: 'dragonborn', backgroundId: 'soldier',
    priority: ['str', 'cha', 'con', 'wis', 'dex', 'int'],
    bonuses: { str: 2, con: 1 },
    skills: ['Persuasion', 'Insight'],
    kit: { weapon: 'Longsword', armor: 'Chain Mail', shield: true },
    spells: { prepared: ['cure-wounds', 'shield-of-faith'], known: [] },
    names: ['Balasar', 'Seraphine', 'Kriv', 'Aurel', 'Donaar', 'Ivory', 'Rhogar', 'Casta'],
  },
];

/** The answers a recipe gives, as Build would have written them. */
function madeChoices(recipe, gifts) {
  const out = { ...(recipe.choices || {}),
    'background:increase': Object.entries(recipe.bonuses).map(([a, n]) => `${a}+${n}`).join(',') };
  if (gifts.feat) out['feat:background'] = gifts.feat;
  if (recipe.magic) {
    const [one, two] = recipe.magic.cantrips;
    Object.assign(out, { 'feat:background:ability': recipe.magic.ability,
      'feat:background:cantrip-1': one, 'feat:background:cantrip-2': two,
      'feat:background:spell': recipe.magic.spell });
  }
  return out;
}

function kitItems(kit, equipment) {
  const items = [];
  const find = (list, name) => (list || []).find((x) => x.name === name);
  if (kit?.weapon) {
    const w = find(equipment?.weapons, kit.weapon);
    if (w) {
      items.push({
        id: `w-${w.id}`, name: w.name, kind: 'weapon', qty: 1, equipped: true,
        damage: w.damage, properties: w.properties, mastery: w.mastery,
        category: w.category, weight: w.weight,
      });
    }
  }
  if (kit?.armor) {
    const a = find(equipment?.armor, kit.armor);
    if (a) {
      items.push({
        id: `a-${a.id}`, name: a.name, kind: 'armor', qty: 1, equipped: true,
        ac: a.ac, category: a.category, weight: a.weight,
      });
    }
  }
  if (kit?.shield) {
    const s = find(equipment?.armor, 'Shield');
    if (s) {
      items.push({
        id: `a-${s.id}`, name: s.name, kind: 'armor', qty: 1, equipped: true,
        ac: s.ac, category: s.category, weight: s.weight,
      });
    }
  }
  return items;
}

function forgeOne(recipe, sources, rng, seed, i) {
  const abilities = {};
  recipe.priority.forEach((ab, idx) => { abilities[ab] = STANDARD_ARRAY[idx]; });

  const cls = (sources.classes || []).find((c) => c.id === recipe.classId);
  const bg = (sources.backgrounds || []).find((b) => b.id === recipe.backgroundId);
  const gifts = backgroundGifts(bg);
  const hitDie = cls?.hitDie || 8;
  const conTotal = abilities.con + (recipe.bonuses.con || 0);
  // The one species whose trait is in the hit points (Dwarven Toughness).
  const species = (sources.species || []).find((s) => s.id === recipe.speciesId);
  const tough = (species?.traits || []).some((t) => t.name === 'Dwarven Toughness') ? 1 : 0;
  const maxHp = hitDie + abilityMod(conTotal) + tough;

  const spellIds = new Set((sources.spells || []).map((s) => s.id));
  const keepReal = (ids) => (ids || []).filter((id) => spellIds.has(id));

  return {
    id: `pg-${seed}-${i + 1}`,
    name: rng.pick(recipe.names),
    ruleset: '2024',
    pregen: recipe.id,
    species: recipe.speciesId,
    choices: madeChoices(recipe, gifts),
    background: recipe.backgroundId,
    classes: [{ class: recipe.classId, subclass: null, level: 1 }],
    abilities,
    abilityBonuses: {},
    abilityMethod: 'array',
    skills: [...new Set([...recipe.skills, ...gifts.skills])],
    expertise: [],
    feats: [],
    hp: { max: maxHp, current: maxHp, temp: 0 },
    hitDice: { die: hitDie, remaining: 1 },
    inventory: kitItems(recipe.kit, sources.equipment),
    currency: { gp: 15 },
    spells: recipe.spells
      ? { prepared: keepReal(recipe.spells.prepared),
          known: keepReal(recipe.spells.known) }
      : { prepared: [], known: [] },
    slotState: {},
    resourceState: {},
    toggles: Object.fromEntries((recipe.practised || [])
      .map((w, n) => [`weapon-mastery-${recipe.classId}-${n + 1}`, w])),
    conditions: [],
    exhaustion: 0,
    deathSaves: { successes: 0, failures: 0 },
    // No ownerId - not even null. Absent means unclaimed, and the claim
    // flow is what binds a hero to a seat. No createdAt either: the forge
    // is deterministic and a timestamp would break byte-identity.
  };
}

/**
 * Forge n ready heroes (1..8). Deterministic per seed; the starting recipe
 * rotates so a party of three is not always the same three.
 */
export function forgeParty(n, sources, seed = 1) {
  const rng = seededRng(seed).stream('pregen');
  const count = Math.max(1, Math.min(RECIPES.length, Math.floor(n) || 1));
  const start = rng.int(RECIPES.length);
  const out = [];
  for (let i = 0; i < count; i += 1) {
    const recipe = RECIPES[(start + i) % RECIPES.length];
    out.push(forgeOne(recipe, sources, rng, seed, i));
  }
  return out;
}

/**
 * One ready hero for somebody building alone. Made like any other of theirs:
 * a new id, a date, and the kit in the pack already.
 */
export function forgeHero(recipeId, sources, id, seed = Date.now() % 1e6) {
  const recipe = RECIPES.find((r) => r.id === recipeId);
  if (!recipe) return null;
  const hero = forgeOne(recipe, sources, seededRng(seed).stream('pregen'), seed, 0);
  return { ...hero, id, startingEquipment: 'skipped', createdAt: new Date().toISOString() };
}
