# Target: tests/test_wind.py
"""The wind horses: reading the page, skipping, walking and the storm."""

import pytest

from actions.divines import wind
from actions.care.center import PlaceUnavailable, Wallet


# --- reading the page


class Cell:
    def __init__(self, text):
        self.text = text


class AgePage:
    def __init__(self, text=None):
        self.cells = [] if text is None else [Cell(text)]

    def find_elements(self, by, value):
        return self.cells


@pytest.mark.parametrize(
    "text, years",
    [("Ikä: 3100 vuotta", 3100), ("Ikä: 25 vuotta", 25), ("Ikä: 1 vuosi 6 kuukautta", 1),
     ("Ikä: 5 kuukautta", 0), ("Ikä: muutama tunti", 0), ("Ikä: ???", None)],
)
def test_the_age_is_read_in_years_with_the_age_parser_of_the_bot(text, years):
    assert wind.read_age_years(AgePage(text)) == years


def test_a_page_without_an_age_gives_none():
    assert wind.read_age_years(AgePage()) is None


@pytest.mark.parametrize(
    "text, number",
    [("80.0", 80.0), (" +7", 7.0), ("80,5", 80.5), ("-40.6", -40.6), ("", None), ("x", None)],
)
def test_numbers_are_read_from_the_page(text, number):
    assert wind.parse_number(text) == number


@pytest.mark.parametrize(
    "power, gain, hours",
    [(80, 7, 3), (93, 7, 1), (100, 7, 0), (110, 7, 0), (0, 7, 15), (80, None, 0), (80, 0, 0), (80, 10, 2)],
)
def test_the_hours_that_fill_the_gauge(power, gain, hours):
    assert wind.hours_needed(power, gain) == hours


def test_the_walk_slider_follows_the_names_of_the_page():
    slider = wind.walk_slider("oceans")
    assert slider.open_button == "boutonBalade-oceans"
    assert slider.steps == ("css selector", "#walkoceansSlider li.slider-list")
    assert slider.submit == ("id", "walk-oceans-submit")
    assert slider.errors == ("css selector", "#formbaladeOceans .fieldErrorText")
    assert wind.walk_slider("montagnes").errors[1].startswith("#formbaladeMontagnes")


# --- the stable


@pytest.fixture
def stable(monkeypatch):
    calls = []
    monkeypatch.setattr(wind, "is_in_stable", lambda driver: False)

    def search(driver, name, days, max_price):
        calls.append((name, days, max_price))
        return 200

    monkeypatch.setattr(wind, "search_right_stable", search)
    return calls


def test_a_horse_without_a_stable_gets_one_from_the_wind_search(stable):
    assert wind.find_stable(None, max_price=600) == 200
    assert stable == [("tuulihevoset", 8, 600)]


def test_a_horse_that_is_in_a_stable_is_left_there(monkeypatch, stable):
    monkeypatch.setattr(wind, "is_in_stable", lambda driver: True)
    assert wind.find_stable(None, max_price=600) == 0
    assert stable == []


def test_without_a_price_limit_no_stable_is_searched(stable):
    assert wind.find_stable(None, max_price=None) == 0
    assert stable == []


def test_the_search_price_is_capped_by_the_wallet_and_charged_to_it(stable):
    wallet = Wallet(300)
    wind.find_stable(None, max_price=600, wallet=wallet)
    assert stable[-1][2] == 300
    assert wallet.spent == 200


def test_no_place_within_the_limits_is_a_warning(monkeypatch, caplog):
    monkeypatch.setattr(wind, "is_in_stable", lambda driver: False)

    def none(*args):
        raise PlaceUnavailable("too expensive")

    monkeypatch.setattr(wind, "search_right_stable", none)
    assert wind.find_stable(None, max_price=0) == 0
    assert "too expensive" in caplog.text


# --- the care of one horse


@pytest.fixture
def horse(monkeypatch):
    """The page is scripted: powers are read in turn, gain and age are fixed."""
    state = {"age": 100, "gain": 7.0, "powers": [80.0], "walk": "oceans"}
    events = []

    def power(driver):
        return state["powers"].pop(0) if len(state["powers"]) > 1 else state["powers"][0]

    monkeypatch.setattr(wind, "read_age_years", lambda d: state["age"])
    monkeypatch.setattr(wind, "read_gain_per_hour", lambda d: state["gain"])
    monkeypatch.setattr(wind, "read_wind_power", power)
    monkeypatch.setattr(wind, "find_stable", lambda d, m, w=None: events.append("stable") or 0)
    monkeypatch.setattr(wind, "check_right_special_walk", lambda d: state["walk"])
    monkeypatch.setattr(wind, "set_automates", lambda d, n, enabled: events.append(("automate", enabled)))
    monkeypatch.setattr(wind, "take_right_special_walk", lambda d: events.append("auto walk"))
    monkeypatch.setattr(
        wind, "run_slider",
        lambda d, slider, at_most=None: events.append(("walk", slider.open_button, at_most)) or at_most,
    )
    monkeypatch.setattr(wind, "default_care", lambda d, feed, full_oats=False: events.append(("care", feed, full_oats)))
    monkeypatch.setattr(wind, "start_storm", lambda d: events.append("storm") or True)
    return state, events


def test_a_horse_of_3100_years_is_left_alone(horse):
    state, events = horse
    state["age"] = 3100
    assert wind.care_wind_horse(None, "normal") is False
    assert events == []


def test_a_horse_of_3099_years_is_cared_for(horse):
    state, events = horse
    state["age"] = 3099
    assert wind.care_wind_horse(None, "normal") is True


@pytest.mark.parametrize("gain", [4.0, 0.0, None])
def test_a_walk_with_less_than_five_points_means_no_care(horse, gain):
    state, events = horse
    state["gain"] = gain
    assert wind.care_wind_horse(None, "normal") is False
    assert events == []


def test_five_points_are_enough(horse):
    state, events = horse
    state["gain"] = 5.0
    assert wind.care_wind_horse(None, "normal") is True


def test_a_full_gauge_means_the_storm_and_nothing_else(horse):
    state, events = horse
    state["powers"] = [100.0]
    wind.care_wind_horse(None, "normal")
    assert events == ["stable", "storm"]


def test_a_few_points_to_get_are_walked_by_hand_with_the_care_in_between(horse):
    state, events = horse
    state["powers"] = [87.0, 87.0, 94.0, 94.0, 94.0]  # first read, then after each pass
    wind.care_wind_horse(None, "normal")
    assert ("automate", False) in events
    walks = [e for e in events if isinstance(e, tuple) and e[0] == "walk"]
    assert walks[0] == ("walk", "boutonBalade-oceans", 4)  # 2 hours = step 4
    assert ("care", "normal", True) in events  # full oats
    assert events.index(("care", "normal", True)) > events.index(walks[0])
    assert events[-1] != "storm"


def test_three_hours_to_get_is_too_much_for_one_walk_so_the_automation_does_it(horse):
    state, events = horse
    state["powers"] = [80.0]  # 20 points at 7 an hour: 3 hours, and a wind horse walks 2 at most
    wind.care_wind_horse(None, "normal")
    assert "auto walk" in events
    assert not [e for e in events if isinstance(e, tuple) and e[0] == "walk"]


def test_two_hours_to_get_are_walked_by_hand(horse):
    state, events = horse
    state["powers"] = [86.0, 86.0, 100.0, 100.0]  # 14 points: 2 hours
    wind.care_wind_horse(None, "normal")
    assert ("walk", "boutonBalade-oceans", 4) in events
    assert "auto walk" not in events


def test_many_points_to_get_are_left_to_the_automation(horse):
    state, events = horse
    state["powers"] = [20.0]
    wind.care_wind_horse(None, "normal")
    assert ("automate", True) in events
    assert "auto walk" in events
    assert not [e for e in events if isinstance(e, tuple) and e[0] == "walk"]


def test_the_storm_is_the_last_thing_when_the_gauge_gets_full(horse):
    state, events = horse
    state["powers"] = [93.0, 93.0, 100.0, 100.0]
    wind.care_wind_horse(None, "normal")
    assert events[-1] == "storm"
    assert events.index("storm") > events.index(("care", "normal", True))


def test_no_plus_walk_means_no_walking(horse):
    state, events = horse
    state["walk"] = False
    wind.care_wind_horse(None, "normal")
    assert not [e for e in events if isinstance(e, tuple) and e[0] == "walk"]


def test_the_walks_are_checked_again_but_not_endlessly(horse):
    state, events = horse
    state["powers"] = [86.0]  # the gauge never moves: 2 hours needed again and again
    wind.care_wind_horse(None, "normal")
    walks = [e for e in events if isinstance(e, tuple) and e[0] == "walk"]
    assert len(walks) == 2 * wind.WALK_PASSES