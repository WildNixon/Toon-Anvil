/**
 * How good the measure of a subclass is, in words, for the fold "How good this
 * measure is": in the list, on the bench and on the printed page.
 *
 * The share of planted faults it finds and `say` are read out of
 * subclass-numbers.js, which tools/scales.mjs writes, so they cannot drift from
 * the proof. What no fight plays stands here by hand, for a script cannot know
 * what it does not play. tests/test_balance_choice.py holds what of it can be played.
 */

import { idOf, isWritten, WRITTEN } from '../measured.js';
import NUMBERS from './subclass-numbers.js';

/** The share of the biggest planted faults that was to be found. tools/scales.mjs asks for it too. */
export const TARGET = 0.80;

/** The standard subclass of these does nothing in a fight here, so one of the user's own stands beside a hero without any. */
export const BARE = Object.freeze(['monk', 'rogue', 'wizard']);

/** Why "Keep all" leaves a strong one of them alone: its strength was measured from nothing. */
export const BARE_DOUBT = 'It stood beside a hero with no subclass, so nobody can say that it is too strong.';
/** What a row of such a class says: when it came out strong, and when it did not. */
export const bareWords = (against, strong = true) => `No fight here shows what ${against} gives. So yours stood beside a hero with no subclass, and ${strong ? 'it may look stronger than it is' : 'this does not say that it is balanced'}.`;

/** The standard classes that cast spells in these fights and seldom strike. tools/scales.mjs plants weapon gifts on them, and finds next to none. */
export const CASTERS = Object.freeze(['bard', 'cleric', 'druid', 'sorcerer', 'warlock', 'wizard']);

/** What is said of rules for attacks with a weapon, on one of these: `names` in words, of so `many` features. */
export const weaponWords = (names, many, strong = false) => `${names} ${many > 1 ? 'change' : 'changes'} attacks with a weapon, and that is hardly seen here: a spellcaster casts spells in these fights.${
  strong ? '' : ' This does not say that it is balanced.'}`;

const share = (x) => `${Number((x * 100).toFixed(1))}%`;

/** What the written campaign does not play, or knows too little of. */
const MISSING = [
  'There is no map. Pushing a foe, speed, range, sight and cover count for nothing.',
  'What the standard classes do for their friends is played: healing, Bardic Inspiration, Bless and the like. For your own subclass that is so only where a rule of the kind Help for friends says who gets what, how much and when. The app reads such a rule out of the words where it can, and it misses some wordings. Look at the feature, and add the rule by hand where it is missing.',
  'The gifts to friends it was tried with were given to it as rules. So how many it finds says nothing about how well the app reads such help out of the words of a page.',
  'Moving a friend counts for nothing. Help that hangs on another feature by its name, on a stance, or on anything else the app does not understand to the last word, makes no rule: a wrong one would be worse.',
  'Who is given better weapons by the subclass carries them from level 1 here, also when the training comes later. Of single weapons and of shields in a subclass nothing more is made.',
  'An armour class for you and your friends that has a price counts for the friends only.',
  'Balance all cannot change the numbers of help for friends yet. It counts them, and changes other numbers of the subclass.',
  'Three things in that are guesses: the three friends are all alike, a friend gives up nothing for a Reaction spent when the hero says so, and how many friends an area reaches.',
  'Help for friends makes the Bard about 16 points stronger here than without it. That is accepted, and part of what a Bard is measured against.',
  'Of what the foes can do, some is not read: walls, curses, and what comes only to somebody who is held already.',
  'A spellcaster in these fights casts spells. Gifts to a weapon are hardly seen there.',
  'A bonus to saves counts for little here: +3 for the hero is worth about 1 point and +6 about 3. For all three friends it is about 2 and 4.',
  'A bonus to armour class does nothing for a hero who wears no armour.',
  'Weapon masteries and feats are left out.',
  'Talking is not in this number, and has a line of its own. Sneaking and exploring are not judged at all.',
  'For the Monk, Rogue and Wizard no fight shows what the standard subclass gives. Yours stands beside a hero with no subclass there, and may look stronger than it is. Keep all leaves such a one as it is.',
  'When two things in a subclass are too strong at once, the change of numbers often stops half way.',
  'Levels 11 to 20 rest on few adventures, and the magic items a hero finds are a guess.',
  'Nobody has checked yet whether it agrees with what players feel at a table.',
];

/** { found, lines: [], missing: [] }: `found` is the first line, and says whether the target was met. */
export function howGood(campaign = null) {
  const { proof, say, any, alike } = NUMBERS.campaigns[isWritten(campaign) ? WRITTEN : idOf(campaign)];
  const { biggest } = proof.found;
  const found = `We planted faults in the standard subclasses on purpose. It found ${share(biggest)} of the biggest ones. The target was ${share(TARGET)}, so the target was ${biggest < TARGET ? 'missed' : 'met'}.`;
  return { found, lines: [found, say, `A class of your own is compared with the closest standard class. Four in five pairs of standard classes lie up to ${share(any)} apart, so there only more than that is a word about the class.${alike < any ? ` Where one of them is clearly the closest, ${share(alike)} is enough.` : ''} How many faults it finds in classes of your own was not measured.`],
    missing: isWritten(campaign) ? MISSING : [] };
}
