# Target: tests/test_state_readers.py
"""Tests for the functions that read a horse's state from its page.

The fake pages follow the real HTML that was copied from the game.
"""

import pytest
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By

from actions.care.care_actions import EQUIP_LINK
from actions.training import state_readers as sr

BARREL_TOOLTIP = (
    'Kesto: <b>2 t</b><br/>'
    'Nopeus: <strong>+</strong><strong dir="ltr">13,04</strong><br/>'
    'Laukka: <strong>+</strong><strong dir="ltr">16,95</strong><br/>'
)
NO_GAINS_TOOLTIP = "Kesto: <b>2 t</b><br/>"


# --- trainable skills: the training summary shows a button only for unfinished trainings


def training_button(word):
    return (By.ID, f"training-{word}-submit")


def test_only_skills_with_a_training_button_are_trainable(make_driver, make_element):
    driver = make_driver({training_button("trot"): [make_element()]})
    assert sr.get_trainable_skills(driver) == ["ravi"]


def test_trainable_skills_come_in_training_order(make_driver, make_element):
    buttons = {training_button(word): [make_element()] for word in ("galop", "endurance", "trot")}
    assert sr.get_trainable_skills(make_driver(buttons)) == ["kestävyys", "ravi", "laukka"]


def test_no_trainable_skills_when_every_training_is_finished(make_driver):
    assert sr.get_trainable_skills(make_driver()) == []


# --- incomplete skills: a skill at its maximum is "dark" (class "complete")

# Label classes copied from a real horse page
REAL_LABEL_CLASSES = {
    "enduranceLabel": "first dashed complete",
    "vitesseLabel": "first dashed",
    "dressageLabel": "first dashed complete",
    "galopLabel": "first dashed",
    "trotLabel": "first dashed",
    "sautLabel": "first  complete",
}


def label_driver(make_driver, make_element, classes):
    return make_driver(
        {(By.ID, label_id): [make_element({"class": css})] for label_id, css in classes.items()}
    )


def test_incomplete_skills_are_the_ones_without_the_complete_class(make_driver, make_element):
    driver = label_driver(make_driver, make_element, REAL_LABEL_CLASSES)
    assert sr.get_incomplete_skills(driver) == ["nopeus", "ravi", "laukka"]


def test_a_class_that_only_contains_the_word_complete_does_not_count(make_driver, make_element):
    classes = {label_id: "first dashed complete" for label_id in REAL_LABEL_CLASSES}
    classes["trotLabel"] = "first dashed incomplete"
    driver = label_driver(make_driver, make_element, classes)
    assert sr.get_incomplete_skills(driver) == ["ravi"]


def test_a_label_without_a_class_attribute_is_incomplete(make_driver, make_element):
    classes = {label_id: "first dashed complete" for label_id in REAL_LABEL_CLASSES}
    driver = label_driver(make_driver, make_element, classes)
    driver.elements[(By.ID, "vitesseLabel")] = [make_element()]
    assert sr.get_incomplete_skills(driver) == ["nopeus"]


def test_a_missing_skills_table_is_an_error_not_an_empty_list(make_driver):
    with pytest.raises(NoSuchElementException):
        sr.get_incomplete_skills(make_driver())


# --- specialisation and equipment


def test_horse_is_equipped_when_the_equip_link_is_missing(make_driver, make_element):
    assert sr.is_equipped(make_driver()) is True
    assert sr.is_equipped(make_driver({EQUIP_LINK: [make_element()]})) is False


def test_is_specialised_follows_get_specialization(monkeypatch, make_driver):
    driver = make_driver()
    monkeypatch.setattr(sr, "get_specialization", lambda d: "classic")
    assert sr.is_specialised(driver) is True
    monkeypatch.setattr(sr, "get_specialization", lambda d: None)
    assert sr.is_specialised(driver) is False


# --- walks


def test_walks_left_checks_the_marker_in_the_tooltip(make_driver, make_element):
    with_points = make_element({"data-tooltip": f"Lenkki {sr.WALK_LEFT_MARKER} 12"})
    without_points = make_element({"data-tooltip": "Ei taitopisteitä"})
    driver = make_driver(
        {
            (By.ID, "boutonBalade-foret"): [with_points],
            (By.ID, "boutonBalade-montagne"): [without_points],
        }
    )
    assert sr.walks_left(driver, "forest") is True
    assert sr.walks_left(driver, "mountain") is False


def test_walks_left_is_false_when_the_button_or_tooltip_is_missing(make_driver, make_element):
    assert sr.walks_left(make_driver(), "forest") is False
    driver = make_driver({(By.ID, "boutonBalade-foret"): [make_element()]})
    assert sr.walks_left(driver, "forest") is False


def test_walks_left_rejects_an_unknown_walk(make_driver):
    with pytest.raises(KeyError):
        sr.walks_left(make_driver(), "beach")


# --- stable and gear


@pytest.mark.parametrize(
    "css_class, expected",
    [
        ("centerLocalisation centerLocalisationForet", "forest"),
        ("centerLocalisation centerLocalisationMontagne", "mountain"),
        ("centerLocalisation centerLocalisationSomewhereElse", "other"),
    ],
)
def test_get_stable_reads_the_location_class(make_driver, make_element, css_class, expected):
    driver = make_driver(fallback=[make_element({"class": css_class})])
    assert sr.get_stable(driver) == expected


def test_get_stable_is_none_when_the_horse_is_not_in_a_center(make_driver):
    assert sr.get_stable(make_driver()) is None


IMAGES = "//www.howrse.fi/media/equideo/image//produits/20/"


def gear_driver(make_driver, make_element, *names):
    return make_driver(fallback=[make_element({"src": IMAGES + name}) for name in names])


def test_the_classic_gear_of_a_stable_is_read_part_by_part(make_driver, make_element):
    driver = gear_driver(
        make_driver,
        make_element,
        "selle-classique-3x_v1713961017.png",
        "bride-classique-3x_v1713961017.png",
        "tapis-classique-1x_v1713961017.png",
        "bonnet-1x_v1713961017.png",  # the other gear is not needed
    )

    assert sr.get_stable_gear_items(driver) == {
        "saddle": "classic",
        "bridle": "classic",
        "pad": "classic",
    }


def test_the_western_gear_of_a_stable_is_recognised(make_driver, make_element):
    driver = gear_driver(
        make_driver,
        make_element,
        "selle-western-3x_v1713961017.png",
        "bride-western-3x_v1713961017.png",
        "tapis-western-1x_v1713961017.png",
    )

    assert sr.get_stable_gear_items(driver) == {
        "saddle": "western",
        "bridle": "western",
        "pad": "western",
    }


def test_a_style_that_is_not_recognised_is_unknown_and_not_classic(make_driver, make_element):
    driver = gear_driver(
        make_driver,
        make_element,
        "selle-something-3x_v1.png",
        "bride-classique-3x_v1.png",
    )

    assert sr.get_stable_gear_items(driver) == {"saddle": "unknown", "bridle": "classic"}


def test_a_stable_without_gear_offers_nothing(make_driver):
    assert sr.get_stable_gear_items(make_driver()) == {}


# --- competitions


def test_competition_gains_skip_hidden_links_and_other_actions(make_driver, make_element):
    links = [
        make_element(
            {"class": "action action-style-4 competition-barrel", "data-tooltip": BARREL_TOOLTIP}
        ),
        make_element(
            {
                "class": "action action-style-4 competition-trail-class",
                "data-tooltip": NO_GAINS_TOOLTIP,
            }
        ),
        # Hidden on days when the rainbow variant is not active
        make_element(
            {"class": "action competition-trail-class-rainbow", "data-tooltip": BARREL_TOOLTIP},
            displayed=False,
        ),
        make_element({"class": "action something-else", "data-tooltip": BARREL_TOOLTIP}),
    ]
    assert sr.get_competition_gains(make_driver(fallback=links)) == {
        "barrel": {"Nopeus": 13.04, "Laukka": 16.95},
        "trail-class": {},
    }


@pytest.mark.parametrize(
    "specialised, equipped, gains, expected",
    [
        (True, True, {"barrel": {"Nopeus": 1.0}}, True),
        (False, True, {"barrel": {"Nopeus": 1.0}}, False),
        (True, False, {"barrel": {"Nopeus": 1.0}}, False),
        (True, True, {"trail-class": {}}, False),
        (True, True, {}, False),
    ],
)
def test_can_compete_for_skills_needs_specialisation_gear_and_gains(
    monkeypatch, make_driver, specialised, equipped, gains, expected
):
    monkeypatch.setattr(sr, "is_specialised", lambda d: specialised)
    monkeypatch.setattr(sr, "is_equipped", lambda d: equipped)
    monkeypatch.setattr(sr, "get_competition_gains", lambda d: gains)
    assert sr.can_compete_for_skills(make_driver()) is expected


WESTERN_GAINS = {
    "barrel": {},
    "trail-class": {},
    "reining": {"Nopeus": 20.0},
}


def test_a_western_horse_cannot_compete_for_skills_that_only_reining_gives(
    monkeypatch, make_driver
):
    monkeypatch.setattr(sr, "is_specialised", lambda d: True)
    monkeypatch.setattr(sr, "is_equipped", lambda d: True)
    monkeypatch.setattr(sr, "get_specialization", lambda d: "western")
    monkeypatch.setattr(sr, "get_competition_gains", lambda d: WESTERN_GAINS)

    assert sr.can_compete_for_skills(make_driver()) is False


def test_a_western_horse_can_compete_when_trail_or_barrel_gives_skills(monkeypatch, make_driver):
    monkeypatch.setattr(sr, "is_specialised", lambda d: True)
    monkeypatch.setattr(sr, "is_equipped", lambda d: True)
    monkeypatch.setattr(sr, "get_specialization", lambda d: "western")
    monkeypatch.setattr(sr, "get_competition_gains", lambda d: {**WESTERN_GAINS, "barrel": {"X": 1.0}})

    assert sr.can_compete_for_skills(make_driver()) is True
    assert set(sr.usable_competition_gains(make_driver())) == {"trail-class", "barrel"}


def test_a_classic_horse_may_use_every_competition(monkeypatch, make_driver):
    monkeypatch.setattr(sr, "get_specialization", lambda d: "classic")
    monkeypatch.setattr(sr, "get_competition_gains", lambda d: WESTERN_GAINS)

    assert sr.usable_competition_gains(make_driver()) == WESTERN_GAINS
