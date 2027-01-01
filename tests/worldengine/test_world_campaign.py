"""The year's campaigns. Every world here is made up in
the test, so nothing below says anything of the DM's map: no map is read, no model is asked, and nothing
is written outside a scratch folder."""
import unittest
from unittest import mock

from .helpers import ROOT, TmpCase, captured
from .test_world_turn import book, refused, shipped

from worldengine import battle, campaign, commander, events, fronts, land, relations, turn
from worldengine.state import State

AMBER, BIRCH, DUNE, ELM = 0, 1, 3, 4
EDGE, SEAT = 2, 3                                        # Amber edge and Birch seat touch by land
OFTEN = {"war_out_of": 8}


def fields(**more):
    """The made-up world with nobody in command, and one province or realm list changed if asked."""
    return {**campaign.made_up(), "commanders": {}, **more}


def war(first=1, since=9, pair=(AMBER, BIRCH), ends=90, code=2):
    out = [0] * (8 * 8 * 4)
    at = 4 * (pair[0] * 8 + pair[1])
    out[at:at + 4] = [ends, since, first, code]
    return out


def called(**men):
    names = fields()["realms"]
    return [men.get(name, 0) for name in names]


def year(world=None, lists=None, over=None, pins=(), holds=(), at=10, seed=7, **extra):
    """One year of the campaign alone, year `at`, with the lists given: (the year before, the year after, events)."""
    world = world or fields()
    given = {"war_now": war(), **extra}
    world = {**world, "reads": ("holder", *given)}
    before = State(at - 1, {**land.lists(world), **campaign.lists(world), **given, **(lists or {})})
    steps = [turn.Step("given", lambda hand: None, writes=sorted(given)), *land.steps(world), *campaign.steps(world)]
    turn.order(steps, before.lists)
    rules = turn.Rules({at: list(pins)}, holds)
    after, out, _notes = turn.turn(before, steps, seed, rules, campaign.numbers(over=over))
    return before, after, out


def pin(kind, subject, other, line="It came to pass as it was written."):
    return {"kind": kind, "subject": subject, "other": other, "line": line}


def drop(kind, subject):
    return {"kind": kind, "subject": subject, "other": "", "since": 0, "until": 99}


def kinds(out):
    return [e["kind"] for e in out]


class CampaignMarch(TmpCase):
    def test_the_file_the_switch_and_the_numbers_as_shipped(self):
        shipped(self, campaign, ("argparse", "sys", "magic"))
        self.assertEqual({k: campaign.numbers()[k] for k in fronts.FRONTS_DEFAULTS}, fronts.numbers())
        self.assertFalse(set(campaign.DEFAULTS) & set(relations.DEFAULTS))           # one namespace with the wars'

    def test_bad_numbers_are_refused_by_name(self):
        for over, word in (({"campaign_pace": 0}, "world_war.json: campaign_pace must be a whole number from 100"),
                           ({"campaign_carry": 2.5}, "campaign_carry must be a whole number"),
                           ({"front_unit": 0}, "front_unit must be a whole number"),
                           ({"commander_trials": 0}, "commander_trials must be a whole number"),
                           ({"tribute": 3}, "tribute is not a number this file has"),
                           ({"campaign_carry": 200}, "campaign_carry is more than campaign_season"),
                           ({"campaign_forage": 800}, "the same food would be both outside the walls and behind them"),
                           ({key: 0 for _, key in campaign.MIX}, "an army needs soldiers of some kind")):
            refused(self, word, lambda: campaign.numbers(over=over))
        rules = turn.Rules(numbers=[(5, "campaign_forage", 900)])                    # and one a ruling brings in
        world = {**fields(), "reads": ("holder",)}
        start = State(9, {**land.lists(world), **campaign.lists(world)})
        refused(self, "a ruling on the numbers of war: campaign_forage and campaign_behind", lambda: turn.turn(
            start, land.steps(world) + campaign.steps(world), 7, rules, campaign.numbers()))

    def test_a_bad_commander_or_fort_is_refused_by_name(self):
        for given, word in (({"Nowhere": {"name": "Orrel", "skill": 1}}, "commanders names Nowhere"),
                            ({"Amber": {"name": "Orrel", "skill": 4}}, "the commander of Amber needs a name in words"),
                            ({"Amber": {"name": "Orrel the 2nd", "skill": 1}}, "the commander of Amber"),
                            (["Amber"], "commanders must be one { ... }")):
            refused(self, word, lambda: campaign.steps(fields(commanders=given)))
        world = fields()
        world["provinces"][SEAT]["fort"] = 5
        refused(self, "Birch seat: fort must be a whole number from 0 to 4", lambda: campaign.steps(world))

    def test_an_army_eats_what_it_carries_then_what_it_finds_then_goes_hungry(self):
        self.assertEqual(campaign.fed(1000, 8, 10, 0), (0, 2, 0))                    # carried food is enough
        self.assertEqual(campaign.fed(730, 14, 10, 100), (0, 0, 8))                  # 730 men, 4 days: 2,920 rations
        self.assertEqual(campaign.fed(730, 14, 10, 2), (3, 0, 2))                    # 730 rations found: 3 days short
        self.assertEqual(campaign.fed(730, 20, 0, 0), (20, 0, 0))

    def test_soldiers_are_counted_in_a_few_bands_and_the_smaller_army_in_fewer(self):
        n = campaign.numbers()
        count = lambda men, great: sum(k for _, k in campaign.bands(men, great, n))
        self.assertEqual((count(12000, 12000), count(6000, 12000), count(100, 12000)), (12, 6, 1))
        self.assertEqual(count(300, 300), 3)                                         # a band is a hundred at the least
        self.assertEqual(campaign.bands(1200, 1200, n),
                         [["heavy_foot", 5], ["pikes", 2], ["light_riders", 2], ["archers", 3]])

    def test_food_decides_how_far_a_war_reaches(self):
        men = dict(called=called(Amber=9000))
        _, fed, out = year(**men, store=[60000] * 24)
        self.assertEqual(kinds(out), ["siege"])
        self.assertGreater(fed.lists["eaten"][SEAT], 0)
        self.assertLessEqual(fed.lists["eaten"][SEAT], 60000 * 400 // 1000)          # only what lies outside the walls
        before, bare, out = year(**men, store=[600 if p == SEAT else 60000 for p in range(24)])
        self.assertEqual((kinds(out), out[0]["subject"], out[0]["other"]), (["retreat"], "Birch seat", "Amber"))
        self.assertIn("no food", " ".join(out[0]["causes"]))
        self.assertEqual(bare.lists["siege"][SEAT], 0)
        self.assertLessEqual(bare.lists["eaten"][SEAT], 240)
        self.assertGreater(sum(bare.lists["fallen"]), sum(fed.lists["fallen"]))      # hunger kills
        _, failed, _ = year(**men, store=[60000] * 24, **{"yield": [10] * 24})       # and a failed harvest starves it
        self.assertLess(failed.lists["eaten"][SEAT], 300)

    def test_a_place_is_eaten_only_once_and_a_sickness_or_a_strong_town_tells(self):
        """600 lie outside the walls. A slow army eats there on the march and again before the walls."""
        slow = dict(called=called(Amber=9000), store=[1500 if p == SEAT else 60000 for p in range(24)])
        _, after, _ = year(**slow, over={"campaign_pace": 6400}, **{"yield": [2000] * 24})
        self.assertTrue(500 < after.lists["eaten"][SEAT] <= 600, after.lists["eaten"][SEAT])
        men = dict(called=called(Amber=9000), store=[60000] * 24)
        well, ill = (sum(year(**men, sick=[k] * 24)[1].lists["fallen"]) for k in (0, 1))
        self.assertIn(ill - 2 * well, (0, 1))
        self.assertEqual(kinds(year(**{**men, "called": called(Amber=500)}, pop=[60000] * 24)[2]), [])

    def test_the_longer_the_march_and_the_war_the_worse_an_army_fights(self):
        skills = []

        def look(one, two, *rest, **more):
            skills.append((one["skill"], two["skill"]))
            return real(one, two, *rest, **more)
        real = battle.fight
        even = dict(called=called(Amber=9000, Birch=8000), store=[60000] * 24)
        with mock.patch.object(battle, "fight", look):
            year(**even)
            year(**even, over={"campaign_pace": 6400})
            year(**{**even, "war_now": war(since=4)})
        (fresh, home), (far, _), (old, old_home) = skills
        self.assertEqual((home, old_home), (1000, 1000 - 5 * 25))                    # five years of it, and no march
        self.assertTrue(far < fresh < 1000 and old == fresh - 5 * 25, skills)


class CampaignYear(unittest.TestCase):
    def test_peace_is_quiet_and_a_war_without_a_border_has_no_front(self):
        for given in (dict(war_now=[0] * 256), dict(war_now=war(pair=(BIRCH, ELM)))):
            before, after, out = year(called=[9000] * 8, **given)
            self.assertEqual((out, sum(after.lists["fallen"]), sum(after.lists["eaten"])), ([], 0, 0))

    def test_only_ships_cross_the_sea(self):
        sea = dict(war_now=war(pair=(DUNE, ELM)), called=called(Dune=9000, Elm=3000))
        self.assertEqual(year(**sea)[2], [])                                         # no ladder: nobody has ships
        self.assertEqual(year(**sea, rung=[0] * 8)[2], [])
        weak = year(**sea, rung=[0, 0, 0, 0, 1, 0, 0, 0])[2]                         # only the weaker side has them
        self.assertTrue(all(e["other"] == "Elm" for e in weak))
        out = year(**sea, rung=[0, 0, 0, 1, 0, 0, 0, 0])[2]
        self.assertEqual((out[0]["subject"], out[0]["other"]), ("Elm seat", "Dune"))

    def test_a_battle_is_fought_once_and_its_dead_come_from_the_soldiers_homes(self):
        with mock.patch.object(battle, "fight", side_effect=battle.fight) as fight:
            before, after, out = year(called=called(Amber=9000, Birch=8000), store=[60000] * 24)
        self.assertEqual((fight.call_count, kinds(out)[0]), (1, "battle"))
        self.assertEqual(out[0]["rank"], 3)                                          # a blunt one: few fell in it
        dead = after.lists["fallen"]
        self.assertTrue(all(dead[:6]) and not any(dead[6:]), dead)                   # Amber's three and Birch's three
        self.assertLess(sum(dead), 9000 + 8000)
        self.assertGreater(dead[1], dead[2])                                         # more from where more live
        self.assertEqual(before.lists["holder"], after.lists["holder"])

    def test_two_battles_never_share_dice_and_the_same_one_always_does(self):
        seeds = []

        def look(one, two, r, system, seed, **more):
            seeds.append(seed)
            return real(one, two, r, system, seed, **more)
        real = battle.fight
        both = war()
        for i, v in enumerate(war(pair=(5, 6))):
            both[i] = both[i] or v
        men = dict(called=called(Amber=9000, Birch=9000, Flint=9000, Gorse=9000), store=[60000] * 24)
        with mock.patch.object(battle, "fight", look):
            _, _, out = year(war_now=both, **men)
            first = list(seeds)
            year(war_now=both, **men)
            year(war_now=both, at=11, **men)
            year(war_now=both, seed=8, **men)
        self.assertEqual((len(first), kinds(out).count("battle")), (2, 2))
        self.assertEqual(seeds[2:4], first)
        self.assertEqual(len(set(first + seeds[4:])), 6)                             # two places, two years, two worlds
        self.assertTrue(all(s % 2 == 0 for s in seeds))

    def test_no_more_die_than_there_are_and_the_sick_are_not_buried_twice(self):
        world = fields()
        few = [100] * 24
        _, after, _ = year(world, called=called(Amber=9000, Birch=8000), pop=few, ill=[90] * 24, store=[60000] * 24)
        self.assertTrue(any(after.lists["fallen"]))
        self.assertTrue(all(dead <= 10 for dead in after.lists["fallen"]))

    def test_a_commander_s_reason_is_kept_with_the_battle(self):
        world = fields(commanders={"Birch": {"name": "Captain Orrel", "skill": 1}})
        with mock.patch.object(commander, "plan", side_effect=commander.plan) as plan:
            out = year(world, called=called(Amber=9000, Birch=8000), store=[60000] * 24)[2]
        self.assertEqual(plan.call_args.kwargs["side"], 1)
        self.assertIn("Captain Orrel ", " ".join(out[0]["causes"]))

    def test_a_pin_is_kept_in_the_dm_s_words_with_a_war_or_without(self):
        for now in (war(), [0] * 256):
            for kind in campaign.KINDS:
                before, after, out = year(war_now=now, called=called(Amber=9000, Birch=2500), store=[60000] * 24,
                                          pins=[pin(kind, "Birch seat", "Amber")])
                mine = [e for e in out if e["kind"] == kind]
                self.assertEqual([(e["line"], e["causes"], e["rank"], e["fit"]) for e in mine],
                                 [("It came to pass as it was written.", ["the DM's pin"], 1, True)], kind)
                self.assertGreater(sum(after.lists["fallen"]), 0)
                self.assertEqual(after.lists["siege"][SEAT] > 0, kind == "siege" or "siege" in kinds(out))

    def test_a_dropped_event_leaves_the_world_as_it_was(self):
        even = dict(called=called(Amber=9000, Birch=8000), store=[60000] * 24)
        self.assertIn("battle", kinds(year(**even)[2]))
        before, after, out = year(**even, holds=[drop("battle", "Birch seat")])
        self.assertEqual((out, before.lists), ([], after.lists))
        alone = dict(called=called(Amber=9000), store=[600 if p == SEAT else 60000 for p in range(24)])
        before, after, out = year(**alone, holds=[drop("retreat", "Birch seat")])
        self.assertEqual(out, [])
        self.assertEqual(after.lists["siege"], before.lists["siege"])
        before, after, out = year(called=called(Amber=9000), store=[60000] * 24, holds=[drop("siege", "Birch seat")])
        self.assertEqual((out, before.lists), ([], after.lists))                     # and nobody died in its camp

    def test_what_is_kept_as_it_was_offered_changes_no_list(self):
        """Birch seat stocked thinly and fully, with and without an army of its own: each event kept in its own line."""
        begun, seen = {"siege": [900 if p == SEAT else 0 for p in range(24)],
                       "siege_by": [AMBER if p == SEAT else -1 for p in range(24)]}, set()
        for lists in ({}, begun):
            for foe, food in ((0, 60000), (0, 600), (5000, 5000), (5000, 60000), (8000, 60000)):
                given = dict(lists=lists, called=called(Amber=9000, Birch=foe), pop=[60000] * 24,
                             store=[food if p == SEAT else 60000 for p in range(24)])
                _, plain, out = year(**given)
                for e in out:
                    seen.add(e["kind"])
                    _, kept, again = year(**given, pins=[pin(e["kind"], e["subject"], e["other"], e["line"])])
                    self.assertEqual(kinds(again).count(e["kind"]), 1)
                    self.assertEqual({**kept.lists, "holder": 0}, {**plain.lists, "holder": 0}, (foe, food, e["kind"]))
        self.assertEqual(seen, {*campaign.KINDS, "taking"})

    def test_one_army_a_year_goes_to_a_place_that_two_borders_reach(self):
        world = fields()
        world["borders"] = sorted([*world["borders"], (1, SEAT, 4, "land")])
        out = year(world, called=called(Amber=9000, Birch=500), store=[60000] * 24)[2]
        self.assertEqual(kinds(out), ["siege"])

    def test_a_realm_of_any_size_can_go_to_war(self):
        _, after, out = year(called=called(Amber=9 * 10 ** 7, Birch=8 * 10 ** 7), pop=[5 * 10 ** 8] * 24,
                             store=[10 ** 9] * 24)
        self.assertEqual(kinds(out)[0], "battle")
        self.assertLess(0, sum(after.lists["fallen"]))

    def test_three_centuries_under_the_checker_are_the_same_twice_and_change_no_holder(self):
        one, two = (campaign.alone(fields(), 300, 11, OFTEN) for _ in range(2))
        self.assertEqual((one.faults, one.chain[300]), ([], two.chain[300]))
        told = kinds(one.told())
        self.assertTrue(told.count("battle") > 5 and told.count("siege") > 2, told)
        self.assertNotEqual(campaign.alone(fields(), 300, 12, OFTEN).chain[300], one.chain[300])
        self.assertEqual(one.state.lists["holder"], land.lists(fields())["holder"])
        self.assertTrue(all(not any(ch.isdigit() for ch in e["line"]) for e in one.told()))
        planted = one.state.copy()
        planted.year, planted.lists["siege_by"][0] = 301, 99
        self.assertIn("siege_by[0] is 99", turn.judge(one.state, planted, [], bounds=campaign.bounds(fields()))[0])

    def test_at_the_odds_as_shipped_sixteen_centuries_are_no_flood(self):
        run = campaign.alone(fields(), 1600, 3)
        loud = [e for e in run.told() if e["kind"] in (*campaign.KINDS, land.TAKING) and e["rank"] < 3]
        self.assertEqual(run.faults, [])
        self.assertLess(len(loud), 200)

    def test_the_command_tells_a_made_up_world_and_refuses_in_one_line(self):
        code, out, err = captured(campaign.main, ["--years", "60"])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Every number is PROVISIONAL", out)
        self.assertIn("found 0 faults", out)
        self.assertEqual(captured(campaign.main, ["--years", "-1"])[0], 2)


class CampaignField(unittest.TestCase):
    """What each side has won in a war, which the peace reads."""
    AT = 6 * (AMBER * 8 + BIRCH)

    def score(self, lists):
        self.assertEqual(sum(lists["war_field"]), sum(lists["war_field"][self.AT:self.AT + 6]))
        return lists["war_field"][self.AT:self.AT + 6]

    def test_a_battle_counts_for_the_side_that_had_the_field(self):
        seen = set()
        for men in ((9000, 8000), (9000, 4000), (4000, 9000)):
            for seed in range(6):
                _, after, out = year(called=called(Amber=men[0], Birch=men[1]), store=[60000] * 24, seed=seed)
                e = next(e for e in out if e["kind"] == "battle")
                lines = [x.format(a=e["other"], d="Birch" if e["other"] == "Amber" else "Amber", p=e["subject"])
                         for x in campaign.FOUGHT]
                how = lines.index(e["line"])
                self.assertNotEqual(how, 2)
                amber = (how == 0) == (e["other"] == "Amber")
                self.assertEqual(self.score(after.lists),
                                 [9, int(amber), int(not amber), 0, 0, 0])
                seen.add(amber)
        self.assertEqual(seen, {True, False})
        real = battle.fight
        with mock.patch.object(battle, "fight", side_effect=lambda *a, **k: {**real(*a, **k), "winner": None}):
            _, after, out = year(called=called(Amber=9000, Birch=8000), store=[60000] * 24)
        self.assertIn("neither had the field", out[0]["line"])                       # a battle all the same
        self.assertEqual(self.score(after.lists), [9, 0, 0, 0, 0, 1])

    def test_a_place_counts_once_whether_the_dm_keeps_it_or_not_and_a_dropped_one_does_not(self):
        begun = {"siege": [345 if p == SEAT else 0 for p in range(24)],
                 "siege_by": [AMBER if p == SEAT else -1 for p in range(24)]}
        given = dict(lists=begun, called=called(Amber=9000), store=[60000] * 24, pop=[60000] * 24)
        for more, want in (({}, [9, 0, 0, 1, 0, 0]), ({"pins": [pin("taking", "Birch seat", "Amber")]}, [9, 0, 0, 1, 0, 0]),
                           ({"holds": [drop("taking", "Birch seat")]}, [0] * 6)):
            self.assertEqual(self.score(year(**given, **more)[1].lists), want)

    def test_a_province_the_dm_gives_over_in_peace_is_no_place_won(self):
        """The same kind of event is offered when a province goes to the realm of its own people (sheet.py). Keeping
        that, or stating it, is no siege: it counts only for an army that sat there."""
        idle = dict(called=[0] * 8, store=[60000] * 24, pop=[60000] * 24)
        given = [pin("taking", "Birch seat", "Amber")]
        self.assertEqual(self.score(year(**idle, pins=given)[1].lists), [0] * 6)
        sat = {"siege": [60 if p == SEAT else 0 for p in range(24)],
               "siege_by": [AMBER if p == SEAT else -1 for p in range(24)]}
        self.assertEqual(self.score(year(**idle, lists=sat, pins=given)[1].lists), [9, 0, 0, 1, 0, 0])
        other = year(lists=sat, called=called(Amber=9000), store=[60000] * 24, pop=[60000] * 24,
                     pins=[pin("taking", "Birch seat", "Dune")])                     # the DM gave it to a third
        self.assertEqual(self.score(other[1].lists), [0] * 6)

    def test_the_count_goes_with_its_war(self):
        old = [0] * (6 * 64)
        old[self.AT:self.AT + 6] = [9, 2, 1, 0, 1, 1]
        for now, want in ((war(), [9, 2, 1, 0, 1, 1]), (war(since=8), [0] * 6), ([0] * 256, [0] * 6)):
            self.assertEqual(self.score(year(lists={"war_field": old}, war_now=now, called=[0] * 8)[1].lists), want)
        _, after, _ = year(war_now=[0] * 256, called=called(Amber=9000, Birch=8000), store=[60000] * 24,
                           pins=[pin("battle", "Birch seat", "Amber")])
        self.assertEqual(self.score(after.lists), [0] * 6)                           # a battle the DM pinned in peace

    def test_the_last_year_of_a_war_counts_in_its_peace(self):
        """Wars of one year: their only battle is fought in the year of the peace."""
        run = campaign.alone(fields(), 300, 7, {**OFTEN, "war_longest": 1})
        both = [(e, [b for b in run.events[e["year"]] if b["kind"] == "battle" and b["other"] in (e["subject"], e["other"])])
                for e in run.told() if e["kind"] == "peace"]
        both = [(peace, fights) for peace, fights in both if fights and "neither had" not in fights[0]["line"]]
        self.assertGreater(len(both), 5)
        for peace, _ in both:
            self.assertRegex(" ".join(peace["causes"]), "won the field|opened gates|the field was even")
        self.assertEqual(run.faults, [])

    def test_a_battle_is_great_by_how_many_of_both_armies_fell_and_not_by_heads(self):
        seen = {rank: [] for rank in (2, 3)}
        for men in ((900, 800), (900, 500), (9000, 8000), (9000, 5000)):
            for seed in range(8):
                _, after, out = year(called=called(Amber=men[0], Birch=men[1]), store=[60000] * 24, seed=seed,
                                     pop=[men[0] * 2] * 24, over={"campaign_camp": 0, "campaign_hunger": 0})
                fell = sum(after.lists["fallen"])                                    # so only the battle kills
                seen[next(e["rank"] for e in out if e["kind"] == "battle")].append((fell * 1000 >= 70 * sum(men), men[0]))
        self.assertEqual({men for _, men in seen[2]}, {900, 9000})                   # a small world has great ones too
        self.assertEqual([{much for much, _ in seen[rank]} for rank in (2, 3)], [{True}, {False}])

    def test_an_army_split_over_two_borders_fights_small_battles(self):
        rank = lambda **more: [e["rank"] for e in year(store=[60000] * 24, **more)[2] if e["kind"] == "battle"]
        small = dict(called=called(Amber=900, Birch=800), pop=[2000] * 24)
        self.assertEqual([rank(**small, over={"campaign_great": n}) for n in (1, 500)], [[2], [3]])
        both = war()
        for i, v in enumerate(war(pair=(BIRCH, 2))):                                 # Birch fights on two sides, and a
            both[i] = both[i] or v                                                   # part of its army is a small thing
        men = dict(called=called(Amber=20000, Birch=90000, Cedar=40000), war_now=both, pop=[60000] * 24)
        self.assertEqual([e["rank"] for e in year(**men, store=[10 ** 7] * 24, over={"campaign_great": 30})[2]
                          if e["kind"] == "battle"], [3, 2])


class CampaignSiege(unittest.TestCase):
    MEN = dict(called=called(Amber=9000), store=[60000] * 24)

    def test_days_of_food_with_walls_and_a_fort(self):
        n = campaign.numbers()
        self.assertEqual(campaign.holds(1000, 500, 0, 0, n), 182)                    # half a year's food
        self.assertEqual(campaign.holds(1000, 500, 2, 0, n), 182 + 60)
        self.assertEqual(campaign.holds(1000, 500, 2, 3, n), 182 + 60 + 180)
        self.assertEqual(campaign.holds(1000, 90000, 5, 4, n), 900)                  # no place holds for ever
        self.assertEqual(campaign.holds(0, 0, 0, 0, n), 0)

    def last(self, days, world=None, **more):
        """The last year of a siege that has stood so many days."""
        begun = {"siege": [days if p == SEAT else 0 for p in range(24)],
                 "siege_by": [AMBER if p == SEAT else -1 for p in range(24)]}
        return year(world, begun, **{**self.MEN, "pop": [60000] * 24, **more})

    def test_a_siege_goes_on_from_year_to_year_until_the_food_inside_is_gone(self):
        _, after, out = year(**self.MEN, pop=[60000] * 24)
        begun = after.lists["siege"][SEAT]
        self.assertTrue(0 < begun < 180 and after.lists["siege_by"][SEAT] == AMBER)
        _, after, out = self.last(begun)                                             # a year's food: 365 days
        self.assertEqual((out, after.lists["siege"][SEAT]), ([], begun + 180))
        before, after, out = self.last(begun + 180)
        self.assertEqual([(e["kind"], e["subject"], e["other"], e["rank"]) for e in out],
                         [("taking", "Birch seat", "Amber", 1)])
        self.assertEqual((after.lists["siege"][SEAT], after.lists["siege_by"][SEAT]), (0, -1))
        self.assertEqual(after.lists["holder"][SEAT], BIRCH)                         # only offered
        again = year(lists={"siege_fell": after.lists["siege_fell"]}, **self.MEN)[2]
        self.assertEqual(again, [])                                                  # not twice in one war

    def test_walls_a_fort_and_town_walls_each_make_it_longer(self):
        self.assertEqual(kinds(self.last(200)[2]), ["taking"])                       # 380 days against 365
        self.assertEqual(kinds(self.last(200, walls=[1] * 24)[2]), [])
        fort = fields()
        fort["provinces"][SEAT]["fort"] = 1
        self.assertEqual(kinds(self.last(200, fort)[2]), [])
        size = len(campaign.towns.KINDS)
        for state, want in ((1, []), (2, ["taking"])):                               # standing, and a ruin
            built = [0] * (24 * size)
            built[SEAT * size + campaign.towns.WALLS] = state
            self.assertEqual(kinds(self.last(200, built=built)[2]), want)

    def test_a_dropped_taking_leaves_the_place_shut_up_and_untaken(self):
        _, after, out = year(lists={"siege": [345 if p == SEAT else 0 for p in range(24)],
                                    "siege_by": [AMBER if p == SEAT else -1 for p in range(24)]},
                             pop=[60000] * 24, holds=[drop("taking", "Birch seat")], **self.MEN)
        self.assertEqual((out, after.lists["siege"][SEAT], after.lists["siege_fell"][SEAT]), ([], 345, 0))

    def test_the_dm_s_keep_moves_the_holder_and_the_campaign_offers_no_second_taking(self):
        rulings = book()
        rulings.add("keep", 10, "It suits the tale.", "2026-12-24", event="taking", subject="Birch seat", other="Amber",
                    line="Birch seat fell to Amber.")
        run = campaign.alone(fields(), 20, 7, {"war_out_of": 1}, rulings)
        self.assertEqual(run.state.lists["holder"][SEAT], AMBER)
        took = [e for e in run.events[10] if e["kind"] == "taking" and e["subject"] == "Birch seat"]
        self.assertEqual([e["line"] for e in took], ["Birch seat fell to Amber."])
        self.assertEqual(run.faults, [])

    def test_a_taking_the_dm_rules_early_ends_the_siege(self):
        _, after, out = self.last(100, pins=[pin("taking", "Birch seat", "Amber")])
        self.assertEqual((kinds(out), after.lists["holder"][SEAT]), (["taking"], AMBER))
        self.assertEqual((after.lists["siege"][SEAT], after.lists["siege_by"][SEAT]), (0, -1))

    def test_a_relief_that_wins_the_field_ends_the_siege(self):
        _, after, out = self.last(200, called=called(Amber=2000, Birch=40000))
        self.assertEqual((out[0]["kind"], out[0]["other"]), ("battle", "Amber"))
        self.assertIn("held the field", out[0]["line"])
        self.assertEqual((after.lists["siege"][SEAT], after.lists["siege_by"][SEAT]), (0, -1))
        self.assertNotIn("taking", kinds(out))


if __name__ == "__main__":
    unittest.main()
