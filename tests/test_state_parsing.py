# Target: tests/test_state_parsing.py  (run from the repo root: python -m pytest)

from actions.training.state_readers import parse_competition_gains

# Real tooltips from the horse page, as Selenium returns them (HTML decoded)
BARREL_TOOLTIP = (
    'Kesto: <b>2 t</b><br/>'
    'Nopeus: <strong>+</strong><strong dir="ltr">13,04</strong><br/>'
    'Laukka: <strong>+</strong><strong dir="ltr">16,95</strong><br/>'
    'Kestävyys: <strong>+</strong><strong dir="ltr">10,42</strong><br/>'
)
TRAIL_TOOLTIP = "Kesto: <b>2 t</b><br/>"


def test_parses_skill_gains_with_decimal_comma():
    assert parse_competition_gains(BARREL_TOOLTIP) == {
        "Nopeus": 13.04,
        "Laukka": 16.95,
        "Kestävyys": 10.42,
    }


def test_competition_without_skill_gains_gives_empty_dict():
    assert parse_competition_gains(TRAIL_TOOLTIP) == {}


def test_empty_tooltip_gives_empty_dict():
    assert parse_competition_gains("") == {}
