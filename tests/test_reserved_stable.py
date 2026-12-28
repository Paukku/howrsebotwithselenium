# Target: tests/test_reserved_stable.py
"""Tests for moving a horse to a reserved or searched stable (actions/care/center.py)."""

import inspect
from itertools import product

import pytest
from selenium.common.exceptions import TimeoutException

from actions.care import center
from actions.training.horse_decision import HorseState, choose_stable, plan_horse

# The name of move_to_stable's setting parameter (the one that is not driver or stable).
# Passing it by keyword works whatever it is called.
DONE_PARAM = next(
    name
    for name in inspect.signature(center.move_to_stable).parameters
    if name not in ("driver", "stable")
)
DONE_STABLE = {"owner": "Pizkunen", "days": 30, "max_price": 600}


def move(driver, stable, done_stable=DONE_STABLE):
    return center.move_to_stable(
        driver, stable, search_max_price=0, **{DONE_PARAM: done_stable}
    )


def fail_if_called(*args, **kwargs):
    raise AssertionError("this must not be called")


def horse_state(**overrides):
    values = dict(
        age_months=100,
        energy=100,
        in_center=False,
        stable=None,
        forest_walks_left=False,
        mountain_walks_left=False,
        incomplete_skills=[],
        trainable_skills=[],
        can_compete_for_skills=False,
    )
    values.update(overrides)
    return HorseState(**values)


def all_stable_names_the_decision_can_return():
    """Every stable name plan_horse can put in `move_to`, found by trying all situations."""
    names = set()
    for in_center, forest, mountain, incomplete, trainable in product([True, False], repeat=5):
        state = horse_state(
            in_center=in_center,
            stable="forest",
            forest_walks_left=forest,
            mountain_walks_left=mountain,
            incomplete_skills=["ravi"] if incomplete else [],
            trainable_skills=["ravi"] if trainable else [],
        )
        plan = plan_horse(state)
        if plan.move_to:
            names.add(plan.move_to)
    return names


def row_of(make_element, *texts):
    """A row of the reserved list whose buttons have the given texts."""
    return make_element(children=[make_element(text=text) for text in texts])


def buttons_of(row):
    return row.children


def clicked_texts(*rows):
    return [button.text for row in rows for button in row.children if button.clicks]


@pytest.fixture
def on_the_reserved_list(monkeypatch):
    """The horse needs a stable, and the reserved tab opens; the rows are set by the test."""
    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: True)
    monkeypatch.setattr(center, "click_when_ready", lambda *args, **kwargs: None)

    def show(rows):
        monkeypatch.setattr(center, "find_owner_rows", lambda driver, owner, timeout=10: rows)

    return show


# --- the settings


@pytest.mark.parametrize(
    "owner, days, max_price",
    [("", 30, 0), (None, 30, 0), ("Pizkunen", 7, 0), ("Pizkunen", 30, -1),
     ("Pizkunen", 30, "600"), ("Pizkunen", 30, True), ("Pizkunen", "30", 0)],
)
def test_a_bad_offer_is_rejected(owner, days, max_price):
    with pytest.raises(ValueError):
        center.check_stable_offer(owner, days, max_price)


@pytest.mark.parametrize("days", [3, 10, 30, 60])
def test_every_listed_duration_is_accepted(days):
    center.check_stable_offer("Pizkunen", days, 0)


def test_done_stable_needs_all_its_settings():
    with pytest.raises(ValueError, match="max_price"):
        center.check_done_stable({"owner": "Pizkunen", "days": 30})


def test_done_stable_budget_is_optional_but_must_be_a_number():
    center.check_done_stable({**DONE_STABLE})
    center.check_done_stable({**DONE_STABLE, "budget": 5000})
    for budget in (-1, "5000", True):
        with pytest.raises(ValueError, match="budget"):
            center.check_done_stable({**DONE_STABLE, "budget": budget})


# --- choosing the place


def test_a_free_place_is_booked_for_the_wanted_days(monkeypatch, make_driver, make_element,
                                                    on_the_reserved_list):
    row = row_of(make_element, "", "Vapaana", "Vapaana", "Vapaana", "Vapaana", "Hylkää")
    on_the_reserved_list([row])
    monkeypatch.setattr(center, "confirm_registered", fail_if_called)  # free: nothing to check

    price = center.change_to_reserved_stable(make_driver(), "wory", days=60, max_price=0)

    assert price == 0
    assert [button.clicks for button in buttons_of(row)] == [0, 0, 0, 0, 1, 0]  # the 4th = 60 days


def test_a_paid_place_is_booked_when_it_is_within_the_price_limit(
    monkeypatch, make_driver, make_element, on_the_reserved_list
):
    row = row_of(make_element, "", "60", "200", "600", "1 200", "Hylkää")
    on_the_reserved_list([row])
    confirmed = []
    monkeypatch.setattr(center, "confirm_registered", lambda driver, price: confirmed.append(price))

    price = center.change_to_reserved_stable(make_driver(), "Pizkunen", days=30, max_price=600)

    assert price == 600
    assert clicked_texts(row) == ["600"]
    assert confirmed == [600]  # a paid booking is checked


@pytest.mark.parametrize("days, max_price", [(60, 600), (30, 599), (3, 0)])
def test_a_place_above_the_price_limit_is_never_clicked(
    make_driver, make_element, on_the_reserved_list, days, max_price
):
    row = row_of(make_element, "", "60", "200", "600", "1 200", "Hylkää")
    on_the_reserved_list([row])

    with pytest.raises(RuntimeError, match="enimmäishinta"):
        center.change_to_reserved_stable(make_driver(), "Pizkunen", days=days, max_price=max_price)

    assert clicked_texts(row) == []


def test_the_first_row_with_all_the_duration_buttons_is_used(
    make_driver, make_element, on_the_reserved_list
):
    broken = row_of(make_element, "Vapaana", "Hylkää")
    good = row_of(make_element, "", "Vapaana", "Vapaana", "Vapaana", "Vapaana", "Hylkää")
    on_the_reserved_list([broken, good])

    center.change_to_reserved_stable(make_driver(), "wory", days=10, max_price=0)

    assert clicked_texts(broken) == []
    assert [button.clicks for button in buttons_of(good)] == [0, 0, 1, 0, 0, 0]  # the 2nd = 10 days


def test_an_unexpected_layout_is_reported_with_the_button_texts_and_nothing_is_clicked(
    make_driver, make_element, on_the_reserved_list
):
    row = row_of(make_element, "Vapaana", "Hylkää")
    on_the_reserved_list([row])

    with pytest.raises(RuntimeError, match="kestopainiketta") as error:
        center.change_to_reserved_stable(make_driver(), "wory", days=60, max_price=0)

    assert "Vapaana" in str(error.value)
    assert clicked_texts(row) == []


def test_prices_that_do_not_rise_with_the_duration_are_not_trusted(
    make_driver, make_element, on_the_reserved_list
):
    row = row_of(make_element, "600", "200", "60", "1 200")
    on_the_reserved_list([row])

    with pytest.raises(RuntimeError, match="Hinnat"):
        center.change_to_reserved_stable(make_driver(), "Pizkunen", days=3, max_price=10_000)

    assert clicked_texts(row) == []


# --- change_to_reserved_stable: the page


def test_an_invalid_offer_raises_before_the_page_is_touched(monkeypatch, make_driver):
    monkeypatch.setattr(center, "try_click", fail_if_called)
    monkeypatch.setattr(center, "click_when_ready", fail_if_called)

    with pytest.raises(ValueError):
        center.change_to_reserved_stable(make_driver(), "", days=30, max_price=0)
    with pytest.raises(ValueError):
        center.change_to_reserved_stable(make_driver(), "Pizkunen", days=7, max_price=0)


def test_nothing_is_clicked_when_the_horse_is_already_in_a_stable(monkeypatch, make_driver):
    # No registration link means the horse is in a stable already
    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: False)
    monkeypatch.setattr(center, "click_when_ready", fail_if_called)

    assert center.change_to_reserved_stable(make_driver(), "Pizkunen", days=30, max_price=600) == 0


def test_the_registration_link_and_the_reserved_tab_are_clicked_first(monkeypatch, make_driver,
                                                                       make_element):
    clicked = []
    monkeypatch.setattr(
        center, "try_click", lambda driver, locator, *a, **k: clicked.append(locator) or True
    )
    monkeypatch.setattr(
        center, "click_when_ready", lambda driver, locator, *a, **k: clicked.append(locator)
    )
    row = row_of(make_element, "Vapaana", "Vapaana", "Vapaana", "Vapaana")
    monkeypatch.setattr(center, "find_owner_rows", lambda driver, owner, timeout=10: [row])

    center.change_to_reserved_stable(make_driver(), "wory", days=60, max_price=0)

    assert clicked == [center.REGISTRATION_LINK, center.RESERVED_TAB]


def test_an_owner_without_rows_is_reported_with_what_the_list_contains(
    monkeypatch, make_driver, make_element
):
    def no_rows(driver, owner, timeout=10):
        raise TimeoutException()

    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: True)
    monkeypatch.setattr(center, "click_when_ready", lambda *args, **kwargs: None)
    monkeypatch.setattr(center, "find_owner_rows", no_rows)
    pizkunen_link = make_element({"class": "usergroup_3"}, text="Pizkunen")
    driver = make_driver(
        {
            center.OWNER_LINKS: [pizkunen_link, pizkunen_link, make_element(text="wory")],
            ("xpath", "//a[normalize-space()='Pizkunen']"): [pizkunen_link, pizkunen_link],
            ("xpath", center.owner_row("Pizkunen")): [
                row_of(make_element, "", "60"),
                row_of(make_element, "", "60"),
            ],
        }
    )

    with pytest.raises(RuntimeError) as error:
        center.change_to_reserved_stable(driver, "Pizkunen", days=30, max_price=600)

    message = str(error.value)
    assert "'Pizkunen': 2" in message
    assert "'wory': 1" in message
    assert "rivejä: 2" in message
    assert "usergroup_3" in message
    assert "'(tyhjä)': 2" in message


def test_a_paid_booking_that_did_not_work_is_reported(monkeypatch, make_driver):
    class NeverReady:
        def __init__(self, driver, timeout):
            pass

        def until(self, condition):
            raise TimeoutException()

    monkeypatch.setattr(center, "WebDriverWait", NeverReady)

    with pytest.raises(RuntimeError, match="600 equusta"):
        center.confirm_registered(make_driver(), 600)


def test_owner_rows_are_found_by_name_only():
    assert "'Pizkunen'" in center.owner_row("Pizkunen")
    assert "usergroup" not in center.owner_row("Pizkunen")


# --- the own stable


def test_the_own_stable_is_free_and_booked_for_60_days(monkeypatch, make_driver):
    calls = []
    monkeypatch.setattr(
        center,
        "change_to_reserved_stable",
        lambda driver, owner, days, max_price: calls.append((owner, days, max_price)) or 0,
    )

    center.change_to_own_stable(make_driver(), "Testaaja")

    assert calls == [("Testaaja", 60, 0)]


# --- move_to_stable


def test_move_to_stable_uses_the_saved_search_of_every_searched_stable(monkeypatch, make_driver):
    searches = []
    monkeypatch.setattr(
        center,
        "search_right_stable",
        lambda driver, name, days, max_price: searches.append((name, days)),
    )
    monkeypatch.setattr(center, "change_to_reserved_stable", fail_if_called)

    for stable, saved_search in center.STABLE_SEARCHES.items():
        searches.clear()
        assert move(make_driver(), stable) == 0
        assert searches == [saved_search], stable


def test_the_done_stable_uses_the_configured_offer_not_the_stable_name(monkeypatch, make_driver):
    # The name the decision logic gives to a fully trained horse
    done_name = choose_stable(horse_state())
    calls = []
    monkeypatch.setattr(
        center,
        "change_to_reserved_stable",
        lambda driver, owner, days, max_price: calls.append((owner, days, max_price)) or 600,
    )
    monkeypatch.setattr(center, "search_right_stable", fail_if_called)

    price = move(make_driver(), done_name, {"owner": "Pizkunen", "days": 30, "max_price": 600})

    assert calls == [("Pizkunen", 30, 600)]  # not the internal name, which is not an owner
    assert price == 600


def test_move_to_stable_handles_every_stable_name_the_decision_can_return(monkeypatch, make_driver):
    # Contract between plan_horse and move_to_stable: a name that one returns and the
    # other does not know would only show up in the middle of a long run.
    monkeypatch.setattr(center, "search_right_stable", lambda *args, **kwargs: None)
    monkeypatch.setattr(center, "change_to_reserved_stable", lambda *args, **kwargs: 0)

    names = all_stable_names_the_decision_can_return()
    assert names, "the decision logic never asks for a stable move"
    for name in sorted(names):
        move(make_driver(), name)  # raises KeyError for a name that is not handled


def test_the_setting_has_to_be_given_by_keyword(monkeypatch, make_driver):
    # Regression: the owner and the stable name were mixed up when passed by position
    monkeypatch.setattr(center, "change_to_reserved_stable", fail_if_called)
    monkeypatch.setattr(center, "search_right_stable", fail_if_called)
    with pytest.raises(TypeError):
        center.move_to_stable(make_driver(), "forest", DONE_STABLE)


def test_an_unknown_stable_name_is_an_error(make_driver):
    with pytest.raises(KeyError):
        move(make_driver(), "beach")


# --- no place to book: the situation where another stable can be tried


def test_no_place_is_a_kind_of_runtime_error_so_older_handling_still_works():
    assert issubclass(center.PlaceUnavailable, RuntimeError)


def test_a_price_above_the_limit_means_no_place(make_driver, make_element, on_the_reserved_list):
    on_the_reserved_list([row_of(make_element, "", "60", "200", "600", "1 200", "Hylkää")])

    with pytest.raises(center.PlaceUnavailable):
        center.change_to_reserved_stable(make_driver(), "Pizkunen", days=60, max_price=600)


def test_rows_without_duration_buttons_mean_no_place(make_driver, make_element, on_the_reserved_list):
    on_the_reserved_list([row_of(make_element, "Varattu", "Hylkää")])

    with pytest.raises(center.PlaceUnavailable):
        center.change_to_reserved_stable(make_driver(), "wory", days=60, max_price=0)


def test_an_owner_without_rows_means_no_place(monkeypatch, make_driver):
    def no_rows(driver, owner, timeout=10):
        raise TimeoutException()

    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: True)
    monkeypatch.setattr(center, "click_when_ready", lambda *args, **kwargs: None)
    monkeypatch.setattr(center, "find_owner_rows", no_rows)

    with pytest.raises(center.PlaceUnavailable):
        center.change_to_reserved_stable(make_driver(), "wory", days=60, max_price=0)


def test_an_unexpected_layout_is_not_taken_for_a_missing_place(
    make_driver, make_element, on_the_reserved_list
):
    on_the_reserved_list([row_of(make_element, "600", "200", "60", "1 200")])

    with pytest.raises(RuntimeError) as error:
        center.change_to_reserved_stable(make_driver(), "Pizkunen", days=3, max_price=10_000)

    assert not isinstance(error.value, center.PlaceUnavailable)


# --- the own stable, and the fallback stable when it has no place left

FALLBACK = {"owner": "Pizkunen", "days": 30, "max_price": 600}


@pytest.fixture
def stables(monkeypatch):
    """Records the bookings. `own_has_a_place` and `fallback_has_a_place` are set by the test."""

    class Stables(list):
        own_has_a_place = True
        fallback_has_a_place = True
        own_error = None

    booked = Stables()

    def own(driver, owner):
        booked.append(("own", owner))
        if booked.own_error is not None:
            raise booked.own_error
        if not booked.own_has_a_place:
            raise center.PlaceUnavailable("ei vapaata paikkaa")
        return 0

    def reserved(driver, owner, days, max_price):
        booked.append(("fallback", owner, days, max_price))
        if not booked.fallback_has_a_place:
            raise center.PlaceUnavailable("ei paikkaa")
        return 600

    monkeypatch.setattr(center, "change_to_own_stable", own)
    monkeypatch.setattr(center, "change_to_reserved_stable", reserved)
    return booked


def test_the_own_stable_is_used_when_it_has_a_place(stables, make_driver):
    price = center.change_to_own_stable_or_fallback(make_driver(), "wory", FALLBACK)

    assert stables == [("own", "wory")]
    assert price == 0


def test_the_fallback_stable_is_used_when_the_own_stable_has_no_place(stables, make_driver, caplog):
    stables.own_has_a_place = False

    price = center.change_to_own_stable_or_fallback(make_driver(), "wory", FALLBACK)

    assert stables == [("own", "wory"), ("fallback", "Pizkunen", 30, 600)]
    assert price == 600
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_no_place_anywhere_is_reported_to_the_caller(stables, make_driver):
    stables.own_has_a_place = False
    stables.fallback_has_a_place = False

    with pytest.raises(center.PlaceUnavailable):
        center.change_to_own_stable_or_fallback(make_driver(), "wory", FALLBACK)


def test_other_problems_in_the_own_stable_do_not_lead_to_paying_for_the_fallback(
    stables, make_driver
):
    stables.own_error = RuntimeError("the page does not look right")

    with pytest.raises(RuntimeError):
        center.change_to_own_stable_or_fallback(make_driver(), "wory", FALLBACK)

    assert stables == [("own", "wory")]


# --- the setting of a stable carries its name into the error messages


def test_the_name_of_the_setting_is_in_the_error_message():
    with pytest.raises(ValueError, match="divines.fallback_stable"):
        center.check_done_stable({"owner": "Pizkunen"}, name="divines.fallback_stable")
    with pytest.raises(ValueError, match="divines.fallback_stable.budget"):
        center.check_done_stable({**FALLBACK, "budget": -1}, name="divines.fallback_stable")