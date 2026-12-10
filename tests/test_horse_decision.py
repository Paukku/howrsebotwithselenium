# Target: tests/test_horse_decision.py  (run from the repo root: python -m pytest)

from itertools import product

from actions.training.horse_decision import (
    MAX_TRAINING_AGE_MONTHS,
    Action,
    HorseState,
    age_in_months,
    choose_competition,
    plan_horse,
    usable_competitions,
)


def make_state(**overrides):
    values = dict(
        age_months=100,
        energy=100,
        in_center=True,
        stable="forest",
        forest_walks_left=False,
        mountain_walks_left=False,
        incomplete_skills=[],
        trainable_skills=[],
        can_compete_for_skills=False,
    )
    values.update(overrides)
    return HorseState(**values)


def test_age_in_months():
    assert age_in_months("foal") == 0
    assert age_in_months("0y6m") == 6
    assert age_in_months("24y10m") == MAX_TRAINING_AGE_MONTHS == 298


def test_stops_at_24y10m_or_older():
    assert plan_horse(make_state(age_months=298)).action == Action.STOP
    assert plan_horse(make_state(age_months=310)).action == Action.STOP
    assert plan_horse(make_state(age_months=297)).action != Action.STOP


def test_not_in_center_both_walks_left_goes_to_forest():
    plan = plan_horse(
        make_state(in_center=False, stable=None, forest_walks_left=True, mountain_walks_left=True)
    )
    assert (plan.move_to, plan.action) == ("forest", Action.FOREST_WALKS)


def test_not_in_center_only_mountain_walks_left():
    plan = plan_horse(make_state(in_center=False, stable=None, mountain_walks_left=True))
    assert (plan.move_to, plan.action) == ("mountain", Action.MOUNTAIN_WALKS)


def test_not_in_center_nothing_left_all_skills_complete_goes_to_the_done_stable():
    plan = plan_horse(make_state(in_center=False, stable=None))
    assert (plan.move_to, plan.action) == ("done", Action.COMPETE)


def test_not_in_center_nothing_left_skills_incomplete_goes_to_gear_stable():
    state = make_state(
        in_center=False,
        stable=None,
        incomplete_skills=["ravi", "este"],
        trainable_skills=["ravi"],
    )
    plan = plan_horse(state)
    assert (plan.move_to, plan.action, plan.skill) == ("gear", Action.TRAIN_SKILL, "ravi")


def test_forest_walks_in_forest_stable_without_moving():
    plan = plan_horse(make_state(stable="forest", forest_walks_left=True))
    assert (plan.move_to, plan.action) == (None, Action.FOREST_WALKS)


def test_wrong_stable_all_skills_complete_competes_when_it_gives_skills():
    state = make_state(stable="forest", mountain_walks_left=True, can_compete_for_skills=True)
    assert plan_horse(state).action == Action.COMPETE


def test_wrong_stable_all_skills_complete_walks_when_competing_gives_nothing():
    state = make_state(stable="forest", mountain_walks_left=True, can_compete_for_skills=False)
    assert plan_horse(state).action == Action.MOUNTAIN_WALKS


def test_wrong_stable_skills_incomplete_trains_instead_of_walking():
    state = make_state(stable="forest", mountain_walks_left=True, trainable_skills=["nopeus"])
    plan = plan_horse(state)
    assert (plan.action, plan.skill) == (Action.TRAIN_SKILL, "nopeus")


def test_in_center_nothing_left_competes_without_moving():
    plan = plan_horse(make_state())
    assert (plan.move_to, plan.action) == (None, Action.COMPETE)


def test_done_stable_only_for_horses_with_all_skills_complete():
    # Try every combination of the yes/no facts that affect the decision
    for in_center, forest, mountain, incomplete, can_compete in product([True, False], repeat=5):
        plan = plan_horse(
            make_state(
                in_center=in_center,
                forest_walks_left=forest,
                mountain_walks_left=mountain,
                incomplete_skills=["ravi"] if incomplete else [],
                can_compete_for_skills=can_compete,
            )
        )
        if plan.move_to == "done":
            assert not in_center and not forest and not mountain and not incomplete


def test_choose_competition_picks_the_one_with_skill_gains():
    gains = {
        "barrel": {"Nopeus": 13.04, "Laukka": 16.95, "Kestävyys": 10.42},
        "trail-class": {},
    }
    assert choose_competition(gains) == "barrel"


def test_choose_competition_prefers_the_larger_total_gain():
    gains = {"a": {"Nopeus": 5.0}, "b": {"Laukka": 4.0, "Ravi": 3.0}}
    assert choose_competition(gains) == "b"


def test_choose_competition_returns_none_when_nothing_gives_skills():
    assert choose_competition({"trail-class": {}}) is None
    assert choose_competition({}) is None


def test_trains_only_skills_whose_training_is_not_finished():
    # Regression: speed is not at its maximum yet (the horse still lacks walks or
    # competitions), but only trot has training left, so only trot may be trained.
    state = make_state(incomplete_skills=["nopeus", "ravi"], trainable_skills=["ravi"])
    plan = plan_horse(state)
    assert (plan.action, plan.skill) == (Action.TRAIN_SKILL, "ravi")


def test_skills_below_maximum_do_not_cause_training_when_all_trainings_are_finished():
    state = make_state(incomplete_skills=["nopeus"], trainable_skills=[])
    assert plan_horse(state).action == Action.COMPETE


def test_low_energy_horse_is_only_cared_for():
    state = make_state(energy=49, in_center=False, stable=None, forest_walks_left=True)
    plan = plan_horse(state)
    assert (plan.action, plan.move_to) == (Action.CARE_ONLY, None)


def test_horse_with_exactly_50_energy_still_acts():
    state = make_state(energy=50, stable="forest", forest_walks_left=True)
    assert plan_horse(state).action == Action.FOREST_WALKS


def test_age_limit_wins_over_low_energy():
    assert plan_horse(make_state(age_months=298, energy=10)).action == Action.STOP


def test_choose_competition_prefers_the_rainbow_variant_on_equal_gains():
    gains = {"dressage": {"Koulu": 5.0}, "dressage-rainbow": {"Koulu": 5.0}}
    assert choose_competition(gains) == "dressage-rainbow"


ALL_COMPETITIONS = {
    "barrel": {"Nopeus": 20.0},
    "cutting": {"Nopeus": 20.0},
    "trail-class": {"Nopeus": 5.0},
    "trail-class-rainbow": {"Nopeus": 5.0},
    "reining": {"Laukka": 9.0},
    "reining-rainbow": {"Laukka": 9.0},
    "western-pleasure": {"Laukka": 20.0},
}


def test_a_western_horse_only_enters_trail_and_reining():
    usable = usable_competitions(ALL_COMPETITIONS, "western")
    assert set(usable) == {"trail-class", "trail-class-rainbow", "reining", "reining-rainbow"}


def test_the_competitions_that_give_more_do_not_matter_for_a_western_horse():
    usable = usable_competitions(ALL_COMPETITIONS, "western")
    assert choose_competition(usable) == "reining-rainbow"  # not barrel, which gives more


def test_a_classic_horse_enters_every_competition_it_has():
    classic = {"saut": {"Este": 3.0}, "trot": {"Ravi": 4.0}}
    assert usable_competitions(classic, "classic") == classic
    assert usable_competitions(classic, None) == classic