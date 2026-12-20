import pytest

from actions.care.care_utils import parse_age


@pytest.mark.parametrize(
    "text, expected",
    [
        ("muutama tunti", "foal"),
        ("6 kuukautta", "0y6m"),
        ("2 vuotta", "2y0m"),
        ("1 vuosi 6 kuukautta", "1y6m"),
        ("1 vuosi 1 kuukausi", "1y1m"),
        ("Ikä: 24 vuotta 10 kuukautta", "24y10m"),
    ],
)
def test_parse_age(text, expected):
    assert parse_age(text) == expected


def test_parse_age_raises_on_unknown_text():
    with pytest.raises(ValueError):
        parse_age("ei ikää")


def test_the_page_is_reloaded_and_then_waited_for(monkeypatch, make_driver):
    from actions.care import care_utils

    events = []
    driver = make_driver()
    monkeypatch.setattr(driver, "refresh", lambda: events.append("refresh"))
    monkeypatch.setattr(care_utils, "get_horse_age", lambda d: events.append("page ready"))

    care_utils.reload_horse_page(driver)

    assert events == ["refresh", "page ready"]