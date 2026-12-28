# Target: tests/test_play.py
"""Playing with a horse, against a fake page that follows the real HTML."""

import pytest
from selenium.common.exceptions import TimeoutException

from actions.divines import play


class Step:
    def __init__(self, number, classes):
        self.number = number
        self.classes = classes.split()

    def get_attribute(self, name):
        if name == "class":
            return " ".join(self.classes)
        if name == "data-number":
            return str(self.number)
        return None


class Text:
    def __init__(self, text="", shown=True, value=None):
        self.text = text
        self.shown = shown
        self.value = value

    def is_displayed(self):
        return self.shown

    def get_attribute(self, name):
        return self.value if name == "value" else None


class Page:
    """The slider has a step for every half hour, as on the foal page.

    enabled: the number of whole hours that are not disabled.
    not_allowed: {step: text}, the red text the form shows as soon as that step is selected.
    refused: the steps the page refuses only after the confirm button.
    """

    def __init__(self, enabled=3, slider=play.PLAY_SLIDER):
        self.slider = slider
        self.steps = [Step(0, "slider-list green prior")]
        for n in range(1, 21):
            disabled = "" if n <= enabled * 2 else " disabled"
            self.steps.append(Step(n, "slider-list green" + disabled))
        self.ignores_clicks = False
        self.energy = 100
        self.cost_per_hour = "-9.54"
        self.not_allowed = {}
        self.refused = set()
        self.after_error = ""
        self.submitted = set()

    def selected(self):
        return [s.number for s in self.steps if "selected" in s.classes]

    def find_elements(self, by, value):
        if (by, value) == self.slider.errors:
            chosen = self.selected()
            text = self.not_allowed.get(chosen[0]) if chosen else None
            if not text and chosen and chosen[0] in self.refused and chosen[0] in self.submitted:
                text = self.after_error
            return [Text(text)] if text else [Text("")]
        if (by, value) == play.ENERGY_PER_HOUR:
            return [Text(value=self.cost_per_hour)] if self.cost_per_hour is not None else []
        if (by, value) == self.slider.steps:
            return self.steps
        return []

    def execute_script(self, script, element):
        if element in self.steps and not self.ignores_clicks:
            for step in self.steps:
                if "selected" in step.classes:
                    step.classes.remove("selected")
            element.classes.append("selected")


@pytest.fixture
def clicks(monkeypatch):
    """The page's energy drops by 5 per step number unless the page refuses the play."""
    log = []
    monkeypatch.setattr(play, "click_button_by_id", lambda d, i: log.append(("button", i)) or True)
    monkeypatch.setattr(play, "STEP_WAIT", 0.01)
    monkeypatch.setattr(play, "sleep", lambda: None)
    monkeypatch.setattr(play, "get_energy", lambda driver: driver.energy)
    monkeypatch.setattr(play, "wait_for_energy_change", lambda driver, before: driver.energy)
    monkeypatch.setattr(play, "reload_horse_page", lambda driver: log.append("reload"))

    def submit(driver, locator, **kwargs):
        selected = driver.selected()[0]
        log.append(("submit", selected, locator))
        driver.submitted.add(selected)
        if selected not in driver.refused:
            driver.energy -= selected * 5

    monkeypatch.setattr(play, "click_when_ready", submit)
    return log


def submits(log):
    return [c[1] for c in log if isinstance(c, tuple) and c[0] == "submit"]


def test_the_longest_enabled_step_is_chosen_and_started(clicks):
    page = Page(enabled=3)  # 0..3 hours enabled: step 6
    assert play.play_longest(page) == 6
    assert clicks == [("button", "boutonJouer"), ("submit", 6, play.PLAY_SUBMIT)]


def test_half_hour_steps_count_as_steps_too(clicks):
    page = Page(enabled=3)
    assert play.play_longest(page, at_most=5) == 5


def test_the_play_button_is_pressed_before_the_slider_is_used(clicks):
    play.play_longest(Page())
    assert clicks[0] == ("button", "boutonJouer")


def test_a_horse_without_energy_does_not_play_and_the_open_tab_is_cleared(clicks):
    assert play.play_longest(Page(enabled=0)) == 0
    assert submits(clicks) == []
    assert clicks[-1] == "reload"


def test_a_missing_play_button_means_no_play(monkeypatch, clicks):
    monkeypatch.setattr(play, "click_button_by_id", lambda d, i: False)
    assert play.play_longest(Page()) == 0
    assert clicks == []


def test_a_slider_that_does_not_follow_the_click_is_not_submitted(clicks):
    page = Page()
    page.ignores_clicks = True
    assert play.play_longest(page) == 0
    assert submits(clicks) == []


def test_a_failing_submit_is_logged_not_raised(monkeypatch, clicks, caplog):
    def broken(driver, locator, **kwargs):
        raise TimeoutException("no button")

    monkeypatch.setattr(play, "click_when_ready", broken)
    assert play.play_longest(Page()) == 0
    assert "epäonnistui" in caplog.text


def test_the_confirm_button_starts_the_play():
    assert play.PLAY_SUBMIT == ("id", "formCenterPlaySubmit")


# --- a step the page does not allow


def test_a_step_with_a_red_error_text_is_skipped_without_the_confirm_button(clicks):
    page = Page(enabled=3)
    page.not_allowed = {6: "Et voi suorittaa kyseistä toimintoa, koska tamman on mentävä nukkumaan"}
    assert play.play_longest(page) == 5
    assert submits(clicks) == [5]  # the confirm button was never used for step 6


def test_the_error_text_is_found_only_when_it_shows():
    class Hidden:
        def find_elements(self, by, value):
            return [Text("hidden text", shown=False), Text("   ")]

    assert play.form_error(Hidden()) is None


def test_the_visible_error_text_is_returned():
    class Shown:
        def find_elements(self, by, value):
            return [Text(" Virhe "), Text("")]

    assert play.form_error(Shown()) == "Virhe"


# --- a play that costs a little more than the horse has


def test_a_refused_play_is_retried_with_a_shorter_step(clicks):
    page = Page(enabled=3)
    page.refused = {6}  # the page shows an error only after the confirm button
    assert play.play_longest(page) == 5
    assert submits(clicks) == [6, 5]
    assert "reload" not in clicks


def test_the_error_after_the_confirm_button_is_logged(clicks, caplog):
    page = Page(enabled=3)
    page.refused = {6}
    page.after_error = "Energiaa ei ole tarpeeksi"
    play.play_longest(page)
    assert "Energiaa ei ole tarpeeksi" in caplog.text


def test_when_every_try_fails_the_page_is_reloaded_so_the_slider_does_not_block(clicks):
    page = Page(enabled=5)
    page.refused = {10, 9, 8, 7, 6, 5, 4, 3, 2, 1}
    assert play.play_longest(page) == 0
    assert len(submits(clicks)) == play.PLAY_TRIES
    assert clicks[-1] == "reload"


def test_steps_that_are_not_allowed_do_not_use_up_the_tries(clicks):
    page = Page(enabled=5)
    page.not_allowed = {n: "Et voi nukkua ajoissa" for n in range(10, 4, -1)}  # 10..5
    assert play.play_longest(page) == 4
    assert submits(clicks) == [4]


def test_a_night_with_no_allowed_step_leaves_the_page_reloaded(clicks):
    page = Page(enabled=3)
    page.not_allowed = {n: "Et voi nukkua ajoissa" for n in range(1, 7)}
    assert play.play_longest(page) == 0
    assert submits(clicks) == []
    assert clicks[-1] == "reload"


def test_a_horse_that_plays_at_once_is_not_reloaded(clicks):
    play.play_longest(Page(enabled=2))
    assert "reload" not in clicks


# --- the energy cost of an hour


@pytest.mark.parametrize("value, cost", [("-9.54", 9.54), ("9.54", 9.54), ("0", 0.0), ("x", None), (None, None)])
def test_the_energy_cost_is_read_from_the_page(value, cost):
    page = Page()
    page.cost_per_hour = value
    assert play.energy_per_hour(page) == cost


def test_a_page_without_the_cost_gives_none():
    page = Page()
    page.cost_per_hour = None
    assert play.energy_per_hour(page) is None


@pytest.mark.parametrize(
    "energy, cost, hours",
    [(100, 10, 8), (55, 10, 3), (30, 10, 1), (29, 10, 0), (25, 10, 0), (20, 10, 0),
     (100, 0, 0), (100, -5, 0), (10, 10, 0), (100, 9.54, 8)],
)
def test_the_hours_that_leave_20_percent(energy, cost, hours):
    assert play.hours_for_energy(energy, cost) == hours


def test_the_last_play_limit_uses_the_cost_of_the_page(monkeypatch):
    page = Page()
    page.cost_per_hour = "-10"
    monkeypatch.setattr(play, "get_energy", lambda driver: 55)
    assert play.last_play_limit(page, measured_cost=99) == 6  # 3 hours = step 6


def test_the_measured_cost_is_used_when_the_page_has_none(monkeypatch):
    page = Page()
    page.cost_per_hour = None
    monkeypatch.setattr(play, "get_energy", lambda driver: 55)
    assert play.last_play_limit(page, measured_cost=10) == 6


def test_no_known_cost_means_no_last_play(monkeypatch):
    page = Page()
    page.cost_per_hour = None
    monkeypatch.setattr(play, "get_energy", lambda driver: 100)
    assert play.last_play_limit(page, measured_cost=0) == 0


def test_too_little_energy_means_no_last_play(monkeypatch):
    page = Page()
    monkeypatch.setattr(play, "get_energy", lambda driver: 25)
    assert play.last_play_limit(page, measured_cost=0) == 0


# --- the care rounds


def record_care(monkeypatch):
    order = []
    for name in ("grooming", "stroke", "give_water", "give_carrot"):
        monkeypatch.setattr(play, name, lambda driver, n=name: order.append(n))
    monkeypatch.setattr(play, "feeding", lambda driver, feed: order.append(("feeding", feed)))
    return order


def test_the_toy_round_follows_the_wanted_order(monkeypatch):
    order = record_care(monkeypatch)
    monkeypatch.setattr(play, "play_longest", lambda driver, at_most=None: order.append("play") or 0)

    play.toy_care(None, {}, "automated")

    assert order == [
        "grooming", "play", "stroke", "stroke", "give_water", "give_carrot",
        ("feeding", "automated"), "play",
    ]


@pytest.fixture
def foal(monkeypatch):
    """Energy readings are scripted; play_longest records the (resolved) step limit."""
    order = record_care(monkeypatch)
    energies = []

    def fake_play(driver, at_most=None):
        if callable(at_most):
            at_most = at_most(driver)
        order.append(("play", at_most))
        return at_most if at_most else 6

    monkeypatch.setattr(play, "play_longest", fake_play)
    monkeypatch.setattr(play, "get_energy", lambda driver: energies.pop(0))
    monkeypatch.setattr(play, "wait_for_energy_change", lambda driver, before: energies.pop(0))
    return order, energies


def test_a_foal_is_cared_for_in_the_wanted_order(foal):
    order, energies = foal
    energies += [100, 90, 50]  # before the first play, after it, before the last play
    page = Page()
    page.cost_per_hour = "-10"
    play.foal_care(page, {}, "automated")
    assert order == [
        ("play", 2), ("feeding", "automated"), ("play", None), ("play", None),
        "stroke", "give_water", "give_carrot", ("play", 6),
    ]


def test_a_foal_with_too_little_energy_gets_no_last_play_step(foal):
    order, energies = foal
    energies += [100, 90, 25]
    page = Page()
    page.cost_per_hour = "-10"
    play.foal_care(page, {}, "normal")
    assert order[-1] == ("play", 0)


def test_the_cost_measured_from_the_first_play_is_the_fallback(foal):
    order, energies = foal
    energies += [100, 90, 50]
    page = Page()
    page.cost_per_hour = None  # the page does not tell it
    play.foal_care(page, {}, "normal")
    assert order[-1] == ("play", 6)


# --- the same slider on the sleigh ride form of the reindeer


def test_the_sleigh_ride_uses_its_own_button_slider_and_confirm_button(clicks):
    page = Page(enabled=4, slider=play.SLEIGH_SLIDER)
    assert play.run_slider(page, play.SLEIGH_SLIDER) == 8
    assert clicks == [
        ("button", "boutonBalade-traineau"),
        ("submit", 8, ("id", "walk-traineau-submit")),
    ]


def test_the_sleigh_ride_can_be_limited_to_two_hours(clicks):
    page = Page(enabled=4, slider=play.SLEIGH_SLIDER)
    assert play.run_slider(page, play.SLEIGH_SLIDER, at_most=4) == 4


def test_a_not_allowed_sleigh_ride_is_skipped(clicks):
    page = Page(enabled=4, slider=play.SLEIGH_SLIDER)
    page.not_allowed = {8: "Ei voi"}
    assert play.run_slider(page, play.SLEIGH_SLIDER) == 7


def test_the_sleigh_form_is_not_mixed_up_with_the_play_form():
    assert play.SLEIGH_SLIDER.errors != play.PLAY_SLIDER.errors
    assert play.SLEIGH_SLIDER.steps != play.PLAY_SLIDER.steps