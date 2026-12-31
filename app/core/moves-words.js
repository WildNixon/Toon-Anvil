/**
 * THE WORDS of a faction's move (core/moves.js). Written for this tool, not
 * taken from any book. In a line:
 *
 *   {f} the faction   {o} the other one   {in} " in <region>", or nothing
 *   {r} the region, or "these parts"      {who} the faction as gossip has it:
 *                     by name when players know of it, "somebody" when not
 *
 * The lines are for the DM. A rumour is what people say, and it comes with
 * whether it is true. A hook is what the heroes could do about it.
 */

export const AIMS = {
  power: 'Take power', wealth: 'Grow rich', war: 'Break a rival', secret: 'Finish a secret work',
  faith: 'Spread a belief', order: 'Keep the peace', none: 'Stay out of it',
};

export const STRENGTHS = ['Broken', 'A handful', 'A band', 'A town\'s worth', 'A realm\'s worth', 'Feared everywhere'];

/** How an aim goes on. `up` when it went well, `no` when it did not. */
export const PLAN = {
  power: {
    up: ['{f} puts one of its own in office{in}.', '{f} is owed a favour by those who rule{in}, and calls it in.',
      '{f} takes over a gate, a bridge or a watch{in}, and nobody objects.', '{f} buries an old scandal and gains a seat at the table{in}.'],
    no: ['{f} backs the wrong person{in} and is laughed at.', '{f} pays for a vote{in} and does not get it.', 'Somebody close to {f} talks too much{in}.'],
  },
  wealth: {
    up: ['{f} buys up what everybody will need{in}.', '{f} wins the right to a road, a mine or a market{in}.',
      '{f} is paid in full by somebody who swore never to{in}.', '{f} finds a buyer for something it should not have{in}.'],
    no: ['A shipment of {f} never arrives{in}.', '{f} is cheated{in}, and by a friend.', '{f} pays twice for the same silence{in}.'],
  },
  war: {
    up: ['{f} learns where its enemy sleeps{in}.', '{f} brings in blades from outside{in}.',
      '{f} turns a servant of its enemy{in}.', '{f} takes a strong place{in} without a fight.'],
    no: ['{f} marches on a false report{in}.', 'Hired blades leave {f} with the money{in}.', 'A spy of {f} is found{in}, and sent back without a tongue.'],
  },
  secret: {
    up: ['{f} finds a missing page{in}.', '{f} takes somebody who will not be missed at once{in}.',
      '{f} opens a door{in} that was walled up for a reason.', '{f} tries a small part of the work{in}, and it answers.'],
    no: ['The work of {f} goes wrong{in}, and there is a smell nobody can explain.', 'One of {f} loses their nerve{in} and runs.', '{f} was sold a forgery{in}.'],
  },
  faith: {
    up: ['{f} works a wonder{in}, or something like one.', '{f} feeds the hungry{in}, and they stay to listen.',
      '{f} raises a shrine{in} in one night.', 'Somebody with a great name kneels with {f}{in}.'],
    no: ['A preacher of {f} is caught in a lie{in}.', 'A wonder of {f} fails in front of a crowd{in}.', 'The faithful of {f} quarrel{in} over one word.'],
  },
  order: {
    up: ['{f} clears a bad road{in}.', '{f} settles a feud{in} before it is blood.',
      '{f} hangs up a list of names{in}, and three of them come in by themselves.', '{f} doubles the watch{in}, and people sleep.'],
    no: ['{f} takes the wrong person{in}.', 'A prisoner of {f} is gone in the morning{in}.', 'A captain of {f} is found to be paid by somebody else{in}.'],
  },
};
export const PLAN_RUMOUR = {
  true: ['{who} got what they wanted{in} this week, and did not haggle.', '{who} has new friends{in}, and they are not poor.', '{who} had lights burning all night{in}.'],
  false: ['{who} is finished{in}, and packing.', '{who} did it for the crown{in}. My cousin saw the letter.', 'It was a dragon{in}. My cousin saw it.'],
};
export const PLAN_FAILED_RUMOUR = {
  true: ['Something went badly for {who}{in}. They are asking who talked.', '{who} lost face{in}, and somebody will pay for it.'],
  false: ['{who} never had it so good{in}.', '{who} let it go wrong on purpose{in}. That is how clever they are.'],
};
export const PLAN_HOOK = {
  power: 'Somebody who was pushed aside knows how it was done, and is afraid.',
  wealth: 'What was bought is in a store with four guards and one honest bookkeeper.',
  war: 'The next blow has a day and a place. A frightened messenger carries both.',
  secret: 'Somebody is missing. Their family has a little money and one good clue.',
  faith: 'The wonder left something behind that a careful eye would question.',
  order: 'Somebody innocent is on the list, and the one who wrote it knows.',
};
export const PLAN_FAILED_HOOK = 'What went wrong left a witness, and both sides are looking for them.';

export const DONE = '{f} has done what it set out to do{in}.';
export const DONE_RUMOUR = { true: '{who} got everything they wanted{in}. You will see.', false: '{who} failed, and is hiding it{in}.' };
export const DONE_HOOK = 'It is done, and it has a price. Whoever would undo it must begin with the one who paid.';

export const STRIKE = {
  up: ['{f} burns a storehouse of {o}{in}.', '{f} takes one of {o} alive{in}.', '{f} drives {o} out of a street, a hall or a village{in}.'],
  no: ['{f} comes for {o}{in}, and is thrown back.', '{o} was waiting for {f}{in}.', '{f} strikes at {o}{in} and hits only stones.'],
};
export const STRIKE_RUMOUR = {
  true: ['There was fighting{in} at night, and it was no tavern brawl.', 'Do not walk{in} after dark. Two sides are looking for each other.'],
  false: ['They have made peace{in}. There will be a wedding.', 'It was one drunk{in}, no more.'],
};
export const STRIKE_HOOK = 'Both sides want somebody who belongs to neither. One of them pays, the other remembers.';

export const RECRUIT = {
  up: ['New faces come to {f}{in}, and they are good at what they do.', 'Old members come back to {f}{in}.', 'A smaller band joins {f}{in} whole.'],
  no: ['{f} asks for people{in}, and few come.', 'Those who came to {f}{in} are gone again with the spoons.'],
};
export const RECRUIT_RUMOUR = {
  true: ['{who} is paying well{in} for people who can keep quiet.', 'My nephew has a new coat and will not say who gave it to him.'],
  false: ['They eat the ones who say no{in}.', '{who} takes only left-handed people{in}.'],
};
export const RECRUIT_HOOK = 'There is an open door for somebody new. Going in is easy.';

export const SQUEEZE = {
  up: ['{f} holds back goods{in}, and prices climb.', '{f} asks a toll on the road{in}, and prices climb.'],
  down: ['{f} opens its stores{in}, and prices fall.', '{f} brings wagons in safely{in}, and prices fall.'],
  no: ['{f} tries to set the price{in}, and the market laughs.'],
};
export const SQUEEZE_RUMOUR = {
  true: ['It is not the weather that moves the price{in}. {who} does.'], false: ['The price{in} is the fault of the elves.'],
};
export const SQUEEZE_HOOK = 'One merchant will not play along, and needs a wagon to arrive.';

export const COURT = {
  up: ['{f} and {o} shake hands{in}.', '{f} sends {o} a gift{in}, and it is kept.'],
  no: ['{o} sends the gift of {f} back{in}.', '{f} and {o} talk all night{in} and agree on nothing.'],
};
export const COURT_RUMOUR = {
  true: ['Two who never spoke sat at one table{in}.'], false: ['They will be at war by the new moon{in}. Buy salt.'],
};
export const COURT_HOOK = 'A letter between the two went astray, and whoever holds it can name a price.';

export const PARTY = {
  foe: { up: '{f} sends people after the party{in}.', no: '{f} sends people after the party{in}, and they follow the wrong tracks.' },
  friend: { up: '{f} leaves the party a warning, a key or a safe bed{in}.', no: '{f} means to help the party{in}, and its messenger is taken.' },
  other: { up: '{f} asks around about the party{in}, and likes what it hears.', no: '{f} asks around about the party{in}, and believes the wrong story.' },
};
export const PARTY_RUMOUR = {
  true: ['People are asking about you{in}. By name.'], false: ['There is a price on your heads{in}, and it is a goose.'],
};
export const PARTY_HOOK = {
  foe: 'They come when the party rests, or when it is split. One of them would rather talk.',
  friend: 'They have a small job that only friends are asked to do.',
  other: 'Somebody wants to meet, in a place with two ways out.',
};

/** What a finished quest did to how a faction sees the party. */
export const DEED = {
  up: ['{f} hears who did it{in}, and will not forget it.', 'A friend of {f} drinks to the party{in}.'],
  down: ['{f} hears who did it{in}, and writes the names down.', '{f} counts what it lost{in}, and knows whom to thank.'],
};
export const DEED_RUMOUR = {
  true: ['Everybody{in} knows who did it, and who is not pleased.'], false: ['It was all done by one man{in}, with a spoon.'],
};
export const DEED_HOOK = { up: 'Somebody comes to say thank you, and has a question.', down: 'Somebody comes to ask politely what it would cost to put it right.' };

/** What a region does by itself. `folk` are who could be fought. `price` moves the region's. */
/** Said after a line, when a region changes hands. */
export const HOLDS = '{f} holds {r} now.';

// Effects that a line can lay on the heroes, as the DM's own ones are. Nothing is laid by a turn: the DM presses.
const NIGHT = { rest: 'long' };
const lean = (mode, on) => [{ type: 'advantage_rule', mode, on }];
/** What it does to heroes when a faction that hates or likes them had its way. */
export const PARTY_LAY = {
  foe: { name: 'Watched', says: 'Somebody follows and passes word on. Harder to go unseen.', rules: lean('disadvantage', 'Stealth checks'), harm: true, time: NIGHT },
  friend: { name: 'A name that opens doors', says: 'A friend has spoken for them.', rules: lean('advantage', 'Persuasion checks'), time: NIGHT },
};

/** The sickness of a region. Where the table plays with diseases, core/afflictions.js has more to offer in its place (modes/dm/news.js). */
export const SICKNESS = 'The well sickness';
/** The app's own disease that fits its rumour: it is caught from bad water. */
export const SICKNESS_IS = 'grey-fever';

export const LAND = [
  { line: 'Travellers go missing on the road{in}.', rumour: ['It is wolves.', false], hook: 'The last wagon stands empty, and the horses were cut loose with a knife.', folk: 'humanoid', price: 0.05,
    lay: { name: 'Forewarned', says: 'They know the road is not safe.', rules: lean('advantage', 'initiative'), time: NIGHT } },
  { line: 'Something new hunts{in}.', rumour: ['It only takes those who are alone.', true], hook: 'It has a lair less than a day away. It did not come here by choice.', folk: 'monstrosity' },
  { line: 'A sickness goes from house to house{in}.', rumour: ['Do not drink from the old well.', true], hook: 'A healer asks for a plant that grows where people do not go.', price: 0.1,
    lay: { name: SICKNESS, says: 'Fever and weak knees. Checks are 1 lower.', rules: [{ type: 'check_bonus', value: -1 }, ...lean('disadvantage', 'Constitution saves')], harm: true, time: NIGHT } },
  { line: 'The dead do not lie still{in}.', rumour: ['Somebody took a ring out of a grave.', true], hook: 'The grave is known. So is the thief, and they are frightened.', folk: 'undead',
    lay: { name: 'Grave chill', says: 'Cold that a fire does not help.', rules: lean('disadvantage', 'Wisdom saves'), harm: true, time: NIGHT } },
  { line: 'The stores are short{in}.', rumour: ['The miller has a second cellar.', false], hook: 'A town will pay well for wagons that arrive.', price: 0.15,
    lay: { name: 'Short rations', says: 'Speed is 5 feet lower.', rules: [{ type: 'speed_bonus', value: -5 }], harm: true, time: NIGHT } },
  { line: 'It is a fat week for the markets{in}.', rumour: ['A trader sells real magic, cheap.', false], hook: 'Among the new goods is something that was stolen from a friend.', price: -0.1 },
  { line: 'There is a feast{in} that nobody planned.', rumour: ['The guest of honour is not who they say.', true], hook: 'Everybody who matters is in one hall for one night.', price: -0.05,
    lay: { name: 'Well fed', says: 'Saves are 1 higher.', rules: [{ type: 'save_bonus', value: 1 }], time: NIGHT } },
  { line: 'A ruin comes to light{in}, after rain or digging.', rumour: ['It was empty when they opened it.', false], hook: 'The first to go in came out, and will not speak.', folk: 'construct' },
  { line: 'Lights are seen at night{in}, where nobody lives.', rumour: ['Follow them and you come home old.', false], hook: 'They dance over the same stone each night. Something is under it.', folk: 'fey',
    lay: { name: 'Lights behind the eyes', says: 'They see the lights with their eyes shut.', rules: lean('disadvantage', 'Perception checks'), harm: true, time: { minutes: 60 } } },
  { line: 'A great beast is seen{in}, and the herds are moved.', rumour: ['It is wounded.', true], hook: 'Two hunters want it: one dead, one alive.', folk: 'dragon', price: 0.05 },
  { line: 'Two villages quarrel over water{in}.', rumour: ['Somebody dammed the stream on purpose.', true], hook: 'Both ask for a judge who is not from here.' },
  { line: 'A stranger with a great name arrives{in}, without guards.', rumour: ['They have three days to live.', false], hook: 'They ask for the heroes, and for nobody else.' },
];
