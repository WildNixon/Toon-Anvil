"""Help for the friends of a hero in the written campaign (app/sim/friends.js): only what came of it is
counted. And with it what the same measure brought: foes read in full, and trained arms and armour carried."""
from __future__ import annotations

import unittest

from tests.test_items import NODE
from tests.test_written_campaign import rules

PARTY = """
const camp = structuredClone(campaign);
delete camp.friends.classes;
const N = 12;
const many = (c, own, use = camp) => { const list = Array.from({ length: N }, (_, i) => run(c, own, { seed: i, campaign: use }).metrics);
  return Object.fromEntries(Object.keys(list[0]).map((k) => [k, list.reduce((n, m) => n + m[k], 0) / N])); };
const always = (gives, amount) => ({ type: 'friend_help', when: 'always', gives, amount, to: 'all' });
const turn = (gives, amount) => ({ type: 'friend_help', when: 'turn', gives, amount, to: 1 });
const say = (c, more) => score(many(c, standard(c, more)), many(c)).composite;
"""
# [really, credited] for each round. Really: what the whole party did more, and the hit points it lost less, those given back taken off.
CREDIT = """
const more = (a, b, ...keys) => keys.reduce((n, k) => n + b[k] / b.rounds - a[k] / a.rounds, 0);
const dealt = (a, b) => [more(a, b, 'damageDealt', 'allied', 'lent'), more(a, b, 'damageDealt', 'lent')];
const harm = (a, b) => [more(a, b, 'healed', 'mended') - more(a, b, 'pain'), more(a, b, 'spared', 'kept', 'healed', 'mended')];
"""


@unittest.skipUnless(NODE, "node is not installed")
class HelpForFriends(unittest.TestCase):
    def test_what_helps_a_friend_is_seen_and_more_of_it_counts_for_more(self):
        got = rules(PARTY + """
out.damage = [1, 3, 6].map((n) => say('fighter', always('damage', n)));
out.hit = [1, 2, 4].map((n) => say('fighter', always('hit', n)));
out.ac = [1, 2, 4].map((n) => say('fighter', always('ac', n)));
out.temp = ['1d6', 'level', '2 * level'].map((n) => say('fighter', turn('temp', n)));
out.strike = say('fighter', turn('strike'));
""")
        for kind in ("damage", "hit", "ac", "temp"):
            small, middle, large = got[kind]
            self.assertTrue(0 < small < middle < large, f"{kind}: {got[kind]}")
        self.assertGreater(got["strike"], 0.05)

    def test_what_is_credited_is_what_the_party_gained(self):
        """No invention: the harm and the damage beside the same party without the gift."""
        got = rules(PARTY + CREDIT + """
const fighter = (e) => [many('fighter'), many('fighter', standard('fighter', e))];
out.ac = harm(...fighter(always('ac', 4)));
out.heal = harm(...fighter(turn('heal', 'level')));
out.dealt = dealt(...fighter(always('damage', 3)));
""")
        for name, (really, said) in got.items():
            self.assertGreater(said, 1, name)
            self.assertLess(abs(really - said) / said, 0.25, f"{name}: really {really}, credited {said}")

    def test_every_other_way_to_help_is_played_and_credited_no_more_than_it_did(self):
        """What a homebrew feature may say beside those above. Each against the same party without it."""
        got = rules(PARTY + CREDIT + """
const f = (when, gives, more = {}) => ({ type: 'friend_help', when, gives, to: 1, ...more });
const ways = {
  sure: f('always', 'sure', { to: 'all' }), half: f('always', 'half', { to: 'all' }), ward: f('always', 'ward', { to: 'all' }),
  hurt: f('hurt', 'less', { amount: 'level + 5', react: true }), halved: f('hurt', 'less', { react: true }), struck: f('struck', 'foil', { amount: '1d8', react: true }),
  miss: f('miss', 'roll', { amount: '1d10', react: true }), theirhit: f('theirhit', 'damage', { amount: 'level', react: true }), failed: f('failed', 'again', { react: true }),
  begun: f('initiative', 'temp', { amount: '2 * level', to: 'all' }), rest: f('rest', 'temp', { amount: '3 * level', to: 'all' }),
};
const base = many('fighter');
const total = ([a, b]) => { const h = harm(a, b); const d = dealt(a, b); return [h[0] + d[0], h[1] + d[1]]; };
for (const [k, e] of Object.entries(ways)) out[k] = total([base, many('fighter', standard('fighter', e))]);
""")
        for name, (really, said) in got.items():
            self.assertGreater(said, 0.02, name)
            self.assertGreater(really, 0, name)
            self.assertLess(said, really * 1.35 + 0.3, f"{name}: really {really}, credited {said}")

    def test_help_that_takes_a_part_of_the_turn_or_a_price_is_worth_less_than_help_for_nothing(self):
        got = rules(PARTY + """
const f = (when, more = {}) => ({ type: 'friend_help', when, gives: 'temp', amount: 'level', to: 'all', ...more });
const gift = (...e) => standardWith('fighter', e);
const standardWith = (c, list) => { const s = standard(c, list[0]); s.features.at(-1).effects = list; return s; };
const say2 = (list) => score(many('fighter', gift(...list)), many('fighter')).composite;
out.free = say2([f('turn')]);
out.magic = say2([f('magic')]);
out.once = say2([f('bonus', { cost: { resource: 'Song', amount: 1 } }), { type: 'resource', name: 'Song', max: 1, recharge: 'long' }]);
out.many = say2([f('bonus')]);
out.none = say2([f('bonus', { cost: { resource: 'No Such Pool', amount: 1 } })]);
out.slot = [say2([f('slot', { amount: 'slot' })]), score(many('cleric', standardWith('cleric', [f('slot', { amount: '3 * slot' })])), many('cleric')).composite];
""")
        self.assertGreater(got["free"], got["magic"])
        self.assertGreater(got["many"], got["once"])
        self.assertGreater(got["once"], got["none"])
        self.assertEqual(got["none"], 0)
        self.assertEqual(got["slot"][0], 0)       # a fighter has no slots
        self.assertGreater(got["slot"][1], 0)

    def test_what_the_bard_and_the_cleric_are_credited_is_what_their_party_gained(self):
        """They move the most by it. Damage and harm together: a turn spent on friends is one not spent on a foe.
        The bard is credited too little and not too much, for a friend who stays up does more, and nobody counts that."""
        got = rules(PARTY + CREDIT + """
const N24 = (c, use) => { const list = Array.from({ length: 24 }, (_, i) => run(c, null, { seed: i, campaign: use }).metrics);
  return Object.fromEntries(Object.keys(list[0]).map((k) => [k, list.reduce((n, m) => n + m[k], 0) / 24])); };
for (const c of ['bard', 'cleric']) { const [a, b] = [N24(c, camp), N24(c, campaign)]; const [d, h] = [dealt(a, b), harm(a, b)]; out[c] = [d[0] + h[0], d[1] + h[1]]; }
""")
        for name, (really, said) in got.items():
            self.assertGreater(said, 1, name)
            self.assertLess(said, really * 1.15, f"{name}: really {really}, credited {said}")
            self.assertGreater(said, really * 0.6, f"{name}: really {really}, credited {said}")

    def test_who_guards_friends_is_not_struck_more_for_it(self):
        """A foe goes for the one who is nearly down. With the friends well guarded that was the hero, who then
        came out 13 points less tough, though nothing was taken from them."""
        got = rules(PARTY + """
const guard = [always('ac', 4), always('save', 6), turn('temp', 'level')];
const both = (c, e) => score(many(c, standard(c, ...e)), many(c)).axes.dSurv;
for (const c of ['fighter', 'rogue', 'cleric', 'wizard']) out[c] = both(c, guard);
out.ac = both('fighter', [guard[0]]); out.temp = both('fighter', [guard[2]]);
""")
        for name, tough in got.items():
            self.assertGreater(tough, -0.02, name)

    def test_a_feature_with_rules_of_its_own_is_not_counted_twice(self):
        """What the campaign says of a standard feature goes by its name, and a homebrew one may have the same."""
        got = rules("""
const { friendsOf } = await import(app + 'sim/friends.js');
const cleric = classes.find((c) => c.id === 'cleric');
const sheet = heroOf({ classId: 'cleric', subclassId: null, ...rest, sources, campaign }).to(5);
const names = (effects) => { const { acts, rules } = friendsOf({ classDef: { ...cleric, features: [] }, sub: { features: [{ name: 'Disciple of Life', level: 3, effects }] }, sources, campaign, level: 5, sheet });
  return [...acts, ...rules].map((x) => [x.gives, x.amount.mean]); };
out.plain = names([]); out.own = names([{ type: 'friend_help', when: 'turn', gives: 'temp', amount: 3 }]);
""")
        self.assertEqual(got, {"plain": [["heal", 2]], "own": [["temp", 3]]})

    def test_bless_is_among_what_a_fight_shows(self):
        got = rules("""
const own = await import(app + 'sim/ownhero.js');
const book = { ...rest, sources, notCast: campaign.notCast.spells };
const gives = (name) => ({ type: 'always_prepared_spells', byLevel: { 3: [name] } });
const sub = (name) => ({ ...brew('cleric', gives(name)), id: 'a' });
for (const name of ['Bless', 'Heroism', 'Light']) out[name] = [null, campaign].map((x) => [own.playable(name, book, x), own.inFight(gives(name), new Set(), book, x), own.unweighed(sub(name), null, book, x).length]);
out.cast = run('cleric', standard('cleric', gives('Bless'))).coverage.spells.Bless > 0;
""")
        for name in ("Bless", "Heroism"):
            self.assertEqual(got[name], [[False, False, 1], [True, True, 0]], f"{name}: [in the first campaign, in the written one]")
        self.assertEqual(got["Light"][1], [False, False, 1])
        self.assertTrue(got["cast"])

    def test_a_price_is_asked_of_every_gift(self):
        """What comes with a spell slot, with healing or is always there was given for nothing, also from a pool that does not exist."""
        got = rules(PARTY + """
const f = (when, gives, more = {}) => ({ type: 'friend_help', when, gives, to: 'all', ...more });
const pool = (max) => ({ type: 'resource', name: 'Song', max, recharge: 'long' });
const cost = (resource) => ({ cost: { resource, amount: 1 } });
const base = Object.fromEntries(['wizard', 'cleric', 'fighter'].map((c) => [c, many(c)]));
const say2 = (c, ...list) => score(many(c, standard(c, ...list)), base[c]).composite;
for (const [name, c, ...rule] of [['slot', 'wizard', 'slot', 'temp', { amount: 10 }], ['healing', 'cleric', 'healing', 'heal', { amount: 15 }], ['always', 'fighter', 'always', 'ac', { amount: 4 }]]) {
  const [when, gives, more] = rule;
  out[name] = [f(when, gives, more), f(when, gives, { ...more, ...cost('Song') }), f(when, gives, { ...more, ...cost('No Such Pool') })].map((e) => say2(c, e, pool(1)));
}
""")
        for name, (free, once, none) in got.items():
            self.assertGreater(free, once + 0.005, name)
            self.assertGreater(once, 0, name)
            self.assertEqual(none, 0, name)

    def test_every_pair_the_table_names_is_played_and_no_other_breaks_the_measure(self):
        """A gift with no amount when the hero heals passed as a finished rule, and then the whole measure fell over."""
        got = rules("""
const { HELP_GIVES, HELP_WHEN, HELP_NEEDS } = await import(app + 'homebrew/effects.js');
const { helpPlays } = await import(app + 'sim/executable.js');
const { judge } = await import(app + 'sim/judge.js');
const small = { ...campaign, levels: campaign.levels.filter((l) => [5, 6, 7].includes(l.level)) };
const three = (r) => JSON.stringify([r.metrics.hits, r.metrics.hurt, r.metrics.helps]);
const bare = Object.fromEntries(['cleric', 'fighter'].map((c) => [c, three(run(c, standard(c), { campaign: small }))]));
out.dead = []; out.alive = []; out.broke = [];
for (const when of Object.keys(HELP_WHEN)) for (const gives of Object.keys(HELP_GIVES)) {
  const e = { type: 'friend_help', when, gives, to: 'all', lasts: 'fight', ...(HELP_NEEDS.has(gives) ? { amount: 9 } : {}) };
  try {
    const moved = ['cleric', 'fighter'].some((c) => three(run(c, standard(c, e), { campaign: small })) !== bare[c]);
    if (helpPlays(e) && !moved) out.dead.push(`${when} ${gives}`);
    if (!helpPlays(e) && moved) out.alive.push(`${when} ${gives}`);
  } catch (err) { out.broke.push(`${when} ${gives}: ${err.message}`); }
}
out.judged = (await judge(brew('cleric', { type: 'friend_help', when: 'healing', gives: 'edge', to: 1 }), { campaign: 'written-1' })).after;
""")
        self.assertEqual((got["broke"], got["alive"]), ([], []))
        # Advantage on saves is never worth one's own attack, so a hero who could give it strikes.
        self.assertEqual([x for x in got["dead"] if x not in ("action sure", "magic sure", "forgo sure")], [])
        self.assertIsInstance(got["judged"], (int, float), "and the judge has an answer")

    def test_once_a_turn_the_kind_of_damage_and_the_least_are_kept_to(self):
        got = rules(PARTY + """
const f = (when, gives, more = {}) => ({ type: 'friend_help', when, gives, to: 'all', ...more });
const base = many('fighter');
const say2 = (e) => score(many('fighter', standard('fighter', e)), base).composite;
out.theirs = [{}, { once: true }].map((more) => say2(f('theirhit', 'damage', { amount: 5, ...more })));
out.mine = [{}, { once: true }].map((more) => say2(f('hit', 'temp', { amount: '1d8', ...more })));
out.types = [{}, { types: ['fire'] }, { types: ['thunder'] }].map((more) => say2(f('hurt', 'less', { amount: '2d8', react: true, ...more })));
const { lendOf } = await import(app + 'sim/friends.js');
const at = { level: 5, sheet: { proficiencyBonus: 3, abilities: { cha: 8 } } };
out.least = [{}, { min: 1 }].map((more) => lendOf({ gives: 'save', when: 'always', to: 'all', amount: 'cha', ...more }, at)?.amount.mean ?? null);
""")
        for name in ("theirs", "mine"):
            self.assertGreater(got[name][0], got[name][1] + 0.01, name)
            self.assertGreater(got[name][1], 0.005, name)
        every, fire, thunder = got["types"]
        self.assertGreater(every, fire)
        self.assertGreater(fire, thunder)
        self.assertEqual(got["least"], [None, 1])

    def test_resistance_is_there_once(self):
        """An aura of Resistance and a Reaction that gives it came to a quarter of the harm."""
        got = rules(PARTY + """
const f = (when, gives, more = {}) => ({ type: 'friend_help', when, gives, to: 'all', ...more });
const kept = (...e) => many('fighter', standard('fighter', ...e)).kept;
const aura = f('always', 'half');
const saved = { type: 'reaction_option', name: 'R', action: 'reaction', trigger: 'ally_damaged', response: { kind: 'reduce_damage', resist: true } };
out.kept = [kept(aura), kept(aura, f('hurt', 'half', { react: true })), kept(aura, saved), kept(aura, f('hurt', 'less', { react: true })), kept(f('hurt', 'half', { react: true }))];
""")
        aura, both, saved, halved, alone = got["kept"]
        self.assertEqual([both, saved], [aura, aura])
        self.assertGreater(halved, aura, "a blow that is halved is halved beside it")
        self.assertGreater(alone, 0)

    def test_moving_without_being_struck_counts_for_nothing(self):
        """There is no map: it is named on the screen, and no number is made up for it."""
        got = rules(PARTY + "out.move = say('fighter', always('move', 1));")
        self.assertEqual(got["move"], 0)

    def test_a_class_without_help_for_friends_does_not_move(self):
        got = rules("""
const without = structuredClone(campaign);
delete without.friends;
const three = (m) => [m.hits, m.hurt, m.helps];
for (const c of ['fighter', 'wizard', 'bard', 'cleric', 'paladin']) out[c] = [three(run(c, null).metrics), three(run(c, null, { campaign: without }).metrics)];
""")
        for c in ("fighter", "wizard"):
            self.assertEqual(*got[c], c)
        for c in ("bard", "cleric", "paladin"):
            self.assertNotEqual(*got[c], c)


@unittest.skipUnless(NODE, "node is not installed")
class FoesReadInFull(unittest.TestCase):
    def test_a_save_asked_with_a_bonus_action_or_without_harm_is_read(self):
        got = rules("""
const { readFoe } = await import(app + 'sim/foes.js');
const saves = (id, whole) => { const k = readFoe(monsters.find((x) => x.id === id), { spells, mechanics: m.mechanics }, whole);
  return k.bigs.map((b) => b.save).concat(k.swings.filter((a) => a.then).map(() => 'on a hit')); };
for (const id of ['basilisk', 'medusa', 'gorgon', 'quasit']) out[id] = [saves(id, false), saves(id, true)];
""")
        for name, (before, now) in got.items():
            self.assertEqual(before, [], name)
            self.assertTrue(now, name)

    def test_the_first_campaign_reads_them_as_it_did(self):
        got = rules("""
const { readFoe } = await import(app + 'sim/foes.js');
out.same = monsters.every((x) => !readFoe(x, { spells, mechanics: m.mechanics }).bigs.some((b) => b.quick || !b.parts.length && !b.worth));
out.whole = campaign.foes.whole;
""")
        self.assertEqual(got, {"same": True, "whole": True})


@unittest.skipUnless(NODE, "node is not installed")
class TheyCarryWhatTheyAreTrainedWith(unittest.TestCase):
    def test_a_wizard_trained_with_swords_carries_the_one_that_is_better_in_their_hand(self):
        got = rules("""
const at = (c, own) => { const h = heroOf({ classId: c, subclassId: own ? 'probe' : SIBLING[c], seed: 1, ...rest, sources: { ...sources, homebrew: own ? [own] : [] }, campaign }).to(11);
  return h.attacks.filter((a) => a.name !== 'Unarmed Strike').map((a) => [a.name, a.attackBonus]); };
const martial = { type: 'proficiency', kind: 'weapon', values: ['martial'] };
const byMind = (ab) => ({ type: 'ability_substitution', with: ab, replace: 'str', scope: ['attack'] });
out.plain = at('wizard', null);
out.trained = at('wizard', standard('wizard', martial, byMind('int')));
out.druid = at('druid', standard('druid', martial, byMind('wis')));
""")
        self.assertEqual(got["plain"][0][0], "Dagger")
        # Not a Rapier: it goes by Dexterity, and is worse in their hand.
        self.assertEqual([got["trained"][0][0], got["druid"][0][0]], ["Longsword", "Longsword"])
        self.assertGreater(got["trained"][0][1], got["plain"][0][1])

    def test_who_is_trained_with_medium_armour_wears_it(self):
        """It was worth nothing to a wizard: they went on without."""
        got = rules("""
const at = (c, own) => { const h = heroOf({ classId: c, subclassId: own ? 'probe' : SIBLING[c], seed: 1, ...rest, sources: { ...sources, homebrew: own ? [own] : [] }, campaign });
  return [3, 11].map((l) => { const s = h.to(l); return [h.character.inventory.filter((i) => i.kind === 'armor').map((i) => i.name).join(), s.ac]; }); };
const medium = { type: 'proficiency', kind: 'armor', values: ['medium'] };
for (const c of ['wizard', 'druid', 'cleric', 'fighter', 'monk', 'rogue']) out[c] = [at(c, null), at(c, standard(c, medium))];
""")
        for c in ("wizard", "druid"):
            plain, trained = got[c]
            self.assertNotIn("Chain Shirt", plain[0][0])
            self.assertIn("Chain Shirt", trained[0][0], c)
            self.assertIn("Half Plate Armor" if "Half Plate Armor" in trained[1][0] else "Breastplate", trained[1][0], "and a better one later, as the others do")
            # At level 3 a wizard's Mage Armor is as good, and costs a slot.
            self.assertGreaterEqual(trained[0][1], plain[0][1], c)
            self.assertGreater(trained[1][1], plain[1][1], c)
        for c in ("cleric", "fighter"):
            self.assertEqual(*got[c], f"{c}: they were trained with it already")
        for c in ("monk", "rogue"):
            for before, now in zip(*got[c]):
                self.assertGreaterEqual(now[1], before[1], f"{c}: training is no loss, and what guards better is worn")
        self.assertEqual(got["monk"][1][1][0], "", "a monk soon is guarded better without any")

    def test_no_standard_hero_moves_by_it(self):
        got = rules("""
const kept = structuredClone(campaign); delete kept.hero.picks;
for (const c of Object.keys(SIBLING)) out[c] = JSON.stringify(run(c).metrics) === JSON.stringify(run(c, null, { campaign: kept }).metrics);
""")
        self.assertEqual({c for c, same in got.items() if not same}, set())


if __name__ == "__main__":
    unittest.main()
