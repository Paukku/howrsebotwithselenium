# Target: tests/test_center_limits.py
"""Spending limits of the divine care: the wallet, the fallback stable and the saved searches."""

import pytest

from actions.care import center
from actions.care.center import PlaceUnavailable, Wallet

FALLBACK = {"owner": "Pizkunen", "days": 30, "max_price": 600}


# --- Wallet


def test_a_wallet_without_a_limit_does_not_cap_the_price():
    assert Wallet().cap(600) == 600


def test_a_wallet_caps_the_price_to_what_is_left():
    wallet = Wallet(700)
    wallet.spend(600)
    assert wallet.remaining() == 100
    assert wallet.cap(600) == 100


def test_a_spent_wallet_allows_free_places_only():
    wallet = Wallet(600)
    wallet.spend(600)
    assert wallet.cap(600) == 0
    wallet.spend(50)  # overspending can never make the cap negative
    assert wallet.cap(600) == 0


# --- own stable or fallback


@pytest.fixture
def calls(monkeypatch):
    recorded = []

    def fake_reserved(driver, owner, days, max_price):
        recorded.append((owner, days, max_price))
        if owner == "wory":
            raise PlaceUnavailable("full")
        return 600 if max_price >= 600 else 0

    monkeypatch.setattr(center, "change_to_reserved_stable", fake_reserved)
    return recorded


def test_the_fallback_is_paid_from_the_wallet(calls):
    wallet = Wallet(1000)
    assert center.change_to_own_stable_or_fallback(None, "wory", FALLBACK, wallet) == 600
    assert calls[-1] == ("Pizkunen", 30, 600)
    assert wallet.spent == 600


def test_the_fallback_never_costs_more_than_the_wallet_has_left(calls):
    wallet = Wallet(1000)
    wallet.spent = 700
    center.change_to_own_stable_or_fallback(None, "wory", FALLBACK, wallet)
    assert calls[-1] == ("Pizkunen", 30, 300)


def test_the_own_stable_is_free_and_leaves_the_wallet_alone(monkeypatch):
    monkeypatch.setattr(center, "change_to_reserved_stable", lambda *a, **k: 0)
    wallet = Wallet(100)
    center.change_to_own_stable_or_fallback(None, "wory", FALLBACK, wallet)
    assert wallet.spent == 0


def test_without_a_wallet_the_max_price_of_the_setting_applies(calls):
    center.change_to_own_stable_or_fallback(None, "wory", FALLBACK)
    assert calls[-1] == ("Pizkunen", 30, 600)


# --- center_automated


def test_no_place_anywhere_is_a_warning_and_the_care_goes_on(monkeypatch, caplog):
    monkeypatch.setattr(center, "has_item", lambda driver, name: False)
    def no_place(*args, **kwargs):
        raise PlaceUnavailable("nothing left")

    monkeypatch.setattr(center, "change_to_own_stable_or_fallback", no_place)
    center.center_automated(None, "wory", FALLBACK)
    assert "nothing left" in caplog.text


def test_an_unexpected_layout_still_stops_the_run(monkeypatch):
    monkeypatch.setattr(center, "has_item", lambda driver, name: False)
    def odd(*args, **kwargs):
        raise RuntimeError("prices do not rise")

    monkeypatch.setattr(center, "change_to_own_stable_or_fallback", odd)
    with pytest.raises(RuntimeError):
        center.center_automated(None, "wory", FALLBACK)


# --- the saved searches (forest, mountain) cost equus too


class Cell:
    """A table cell: find_element returns its first child."""

    def __init__(self, children):
        self.children = children

    def find_element(self, by, value):
        return self.children[0]


def search_driver(make_driver, make_element, button_text):
    button = make_element(text=button_text)
    cells = [Cell([make_element()]) for _ in range(8)] + [Cell([button])]
    row = make_element(children=cells)
    from selenium.webdriver.common.by import By

    driver = make_driver({(By.XPATH, "//table[@id='table-0']/tbody/tr[1]"): [row]})
    return driver, button


@pytest.mark.parametrize("text", ["200", "1 200", "20"])
def test_a_paid_search_result_is_not_clicked_when_free_places_only(
    make_driver, make_element, text
):
    driver, button = search_driver(make_driver, make_element, text)
    with pytest.raises(PlaceUnavailable):
        center.register_first_stable(driver, 8, max_price=0)
    assert button.clicks == 0


def test_a_search_result_within_the_limit_is_booked(monkeypatch, make_driver, make_element):
    monkeypatch.setattr(center, "confirm_registered", lambda driver, price: None)
    driver, button = search_driver(make_driver, make_element, "200")
    assert center.register_first_stable(driver, 8, max_price=200) == 200
    assert button.clicks == 1


def test_a_free_search_result_is_booked_without_a_limit(make_driver, make_element):
    driver, button = search_driver(make_driver, make_element, "Vapaana")
    assert center.register_first_stable(driver, 8, max_price=0) == 0
    assert button.clicks == 1


def test_a_button_with_an_unknown_price_is_not_clicked(make_driver, make_element):
    driver, button = search_driver(make_driver, make_element, "Varaa")
    with pytest.raises(RuntimeError):
        center.register_first_stable(driver, 8, max_price=10_000)
    assert button.clicks == 0


def test_move_to_stable_passes_the_search_limit_on(monkeypatch):
    seen = []
    monkeypatch.setattr(
        center, "search_right_stable", lambda d, name, days, max_price=0: seen.append(max_price) or 0
    )
    center.move_to_stable(None, "forest", done_stable=FALLBACK, search_max_price=200)
    assert seen == [200]


# --- no fallback, and the limit setting


def test_without_a_fallback_a_full_own_stable_is_a_missing_place(monkeypatch):
    def full(*args, **kwargs):
        raise PlaceUnavailable("full")

    monkeypatch.setattr(center, "change_to_reserved_stable", full)
    with pytest.raises(PlaceUnavailable):
        center.change_to_own_stable_or_fallback(None, "wory", None)


@pytest.mark.parametrize("value", [-1, "200", None, True, 1.5])
def test_a_bad_price_limit_is_rejected(value):
    with pytest.raises(ValueError, match="stable_max_price"):
        center.check_max_price(value, "training.stable_max_price")


@pytest.mark.parametrize("value", [0, 200, 2400])
def test_a_good_price_limit_is_accepted(value):
    center.check_max_price(value, "training.stable_max_price")


def test_the_search_limit_has_no_default():
    import inspect

    for function in (center.move_to_stable, center.search_right_stable, center.register_first_stable):
        parameter = inspect.signature(function).parameters
        limit = parameter.get("search_max_price") or parameter["max_price"]
        assert limit.default is inspect.Parameter.empty, function.__name__