# Target: tests/test_grid_game.py
"""Tests for playing the grid game on the page (actions/care/grid_game.py).

A fake page follows the real one: the cell ids, the class names and what happens to them are
copied from the HTML of the game.
"""

import logging

import pytest
from selenium.common.exceptions import TimeoutException

from actions.divines import grid_game as gg
from actions.divines.grid_solver import Hint, all_cells, hint_for

COLUMNS, ROWS = 6, 7
HIDDEN_CLASSES = "grid-game__cell grid-game__cell--hidden cursor-pointer"


class FakeCell:
    def __init__(self, game, column, row):
        self.game = game
        self.column, self.row = column, row
        self.classes = HIDDEN_CLASSES

    def get_attribute(self, name):
        return {
            "class": self.classes,
            "data-column": str(self.column),
            "data-row": str(self.row),
        }.get(name)

    def click(self):
        self.game.reveal(self)


class FakeGame:
    """The driver of a page with the grid game. The reward is in `target`."""

    def __init__(self, target=(1, 3), moves=6, present=True, answers=True):
        self.target, self.moves, self.present, self.answers = target, moves, present, answers
        self.cells = {(c, r): FakeCell(self, c, r) for c, r in all_cells(COLUMNS, ROWS)}
        self.clicks = []

    # what the page does when a cell is clicked
    def reveal(self, cell):
        position = (cell.column, cell.row)
        if not self.answers or "cursor-pointer" not in cell.classes:
            return  # a cell that was clicked already, or a game that is over, does nothing
        self.clicks.append(position)
        hint = hint_for(position, self.target)
        if hint == Hint.FOUND:
            cell.classes = "grid-game__cell grid-game__cell--reward align-center"
            self.end()
            return
        names = {
            Hint.VERY_CLOSE: "grid-game__cell--very-close",
            Hint.CLOSE: "grid-game__cell--close",
            Hint.FAR: "grid-game__cell--far",
        }
        cell.classes = f"grid-game__cell {names[hint]}"
        if len(self.clicks) >= self.moves:
            self.end()

    def end(self):
        """When the game is over the hidden cells can no longer be clicked."""
        for cell in self.cells.values():
            if "grid-game__cell--hidden" in cell.classes:
                cell.classes = "grid-game__cell grid-game__cell--hidden"

    # the parts of the driver that the code uses
    def execute_script(self, script, *args):
        assert script == gg.READ_CELLS_SCRIPT
        if not self.present:
            return []
        return [[c.classes, str(c.column), str(c.row)] for c in self.cells.values()]

    def find_element(self, by, value):
        column, row = value.removeprefix("grid-game-").split("-")
        return self.cells[(int(column), int(row))]


@pytest.fixture(autouse=True)
def the_page_answers_at_once(monkeypatch):
    monkeypatch.setattr(
        gg, "click_when_ready", lambda driver, locator, *a, **k: driver.find_element(*locator).click()
    )

    class FakeWait:
        def __init__(self, driver, timeout):
            self.driver = driver

        def until(self, condition):
            if not condition(self.driver):
                raise TimeoutException("the game did not answer")
            return True

    monkeypatch.setattr(gg, "WebDriverWait", FakeWait)


# --- reading the page, with the states of the real game


def test_the_start_of_a_game_is_six_columns_by_seven_rows_with_everything_clickable():
    state = gg.read_grid(FakeGame())

    assert (state.columns, state.rows) == (6, 7)
    assert state.hints == {} and state.reward is None
    assert state.clickable == 42


def test_the_end_of_the_real_game_is_read_as_it_was_on_the_page():
    game = FakeGame(target=(1, 3))
    for position, classes in {
        (1, 1): "grid-game__cell grid-game__cell--close",
        (1, 2): "grid-game__cell grid-game__cell--very-close",
        (3, 2): "grid-game__cell grid-game__cell--close",
        (1, 3): "grid-game__cell grid-game__cell--reward align-center",
    }.items():
        game.cells[position].classes = classes
    game.end()

    state = gg.read_grid(game)

    assert state.reward == (1, 3)
    assert state.hints == {(1, 1): Hint.CLOSE, (1, 2): Hint.VERY_CLOSE, (3, 2): Hint.CLOSE}
    assert state.clickable == 0  # a game that is over cannot be clicked


def test_red_and_orange_are_not_mixed_up():
    game = FakeGame()
    game.cells[(0, 0)].classes = "grid-game__cell grid-game__cell--very-close"
    game.cells[(1, 0)].classes = "grid-game__cell grid-game__cell--close"

    hints = gg.read_grid(game).hints

    assert hints == {(0, 0): Hint.VERY_CLOSE, (1, 0): Hint.CLOSE}


def test_a_revealed_cell_of_another_kind_is_blue_and_its_class_is_logged(caplog):
    caplog.set_level(logging.DEBUG)
    game = FakeGame()
    game.cells[(2, 2)].classes = "grid-game__cell grid-game__cell--cold"

    assert gg.read_grid(game).hints == {(2, 2): Hint.FAR}
    assert "grid-game__cell--cold" in caplog.text


def test_a_page_without_the_game_reads_as_none():
    assert gg.read_grid(FakeGame(present=False)) is None


# --- playing


def test_the_reward_is_found_wherever_it_is_and_within_the_five_clicks_that_are_needed():
    for target in all_cells(COLUMNS, ROWS):
        game = FakeGame(target=target)

        assert gg.play_grid_game(game) is True, target
        assert game.clicks[-1] == target
        assert len(game.clicks) <= 5, target  # the game allows six
        assert len(game.clicks) == len(set(game.clicks))


def test_nothing_is_clicked_when_the_page_has_no_game():
    game = FakeGame(present=False)

    assert gg.play_grid_game(game) is False
    assert game.clicks == []


def test_a_reward_that_is_already_found_is_not_looked_for_again():
    game = FakeGame(target=(1, 3))
    game.reveal(game.cells[(1, 3)])
    game.clicks.clear()

    assert gg.play_grid_game(game) is True
    assert game.clicks == []


def test_a_game_that_was_started_by_hand_is_continued():
    game = FakeGame(target=(4, 5))
    game.reveal(game.cells[(0, 0)])
    game.reveal(game.cells[(5, 6)])
    done_by_hand = len(game.clicks)

    assert gg.play_grid_game(game) is True
    assert len(game.clicks) <= 6
    assert len(game.clicks) > done_by_hand


def test_the_clicks_stay_within_the_moves_of_the_game_and_the_failure_is_a_warning(caplog):
    # With only two clicks the reward cannot always be found
    game = FakeGame(target=(4, 5), moves=2)

    assert gg.play_grid_game(game, moves=2) is False
    assert len(game.clicks) <= 2
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_the_moves_already_made_count_against_the_limit():
    # The page lets the game go on, but the bot has only two clicks to use, and one is made
    game = FakeGame(target=(4, 5), moves=99)
    game.reveal(game.cells[(0, 0)])
    game.clicks.clear()

    assert gg.play_grid_game(game, moves=2) is False
    assert len(game.clicks) <= 1


def test_a_click_that_changes_nothing_stops_the_game_instead_of_repeating_forever(monkeypatch, caplog):
    game = FakeGame(answers=False)
    attempts = []

    def click(driver, cell):
        attempts.append(cell)
        if len(attempts) > 3:
            raise AssertionError("the same cell is clicked again and again")

    monkeypatch.setattr(gg, "click_cell", click)

    assert gg.play_grid_game(game) is False
    assert len(attempts) == 1
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_a_game_that_was_played_earlier_today_is_not_clicked_and_is_not_a_warning(caplog):
    caplog.set_level(logging.INFO)
    game = FakeGame(target=(4, 5), moves=1)
    game.reveal(game.cells[(0, 0)])  # the only click, and it was not the reward
    game.clicks.clear()

    assert gg.play_grid_game(game) is False
    assert game.clicks == []
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]  # it is normal
    assert "jo pelattu" in caplog.text


def test_a_game_that_ends_during_this_run_without_the_reward_is_a_warning(caplog):
    game = FakeGame(target=(4, 5), moves=2)

    assert gg.play_grid_game(game, moves=2) is False
    assert [r for r in caplog.records if r.levelno == logging.WARNING]


def test_a_game_that_does_not_answer_is_an_error_in_the_log_and_not_a_crash(caplog):
    game = FakeGame(answers=False)

    assert gg.play_grid_game(game) is False

    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and errors[0].exc_info is not None


def test_the_grid_is_read_with_one_call_to_the_browser():
    calls = []
    game = FakeGame()
    real = game.execute_script
    game.execute_script = lambda script, *args: calls.append(script) or real(script, *args)

    gg.read_grid(game)

    assert len(calls) == 1


def test_a_game_that_disappears_in_the_middle_is_a_warning(monkeypatch, caplog):
    game = FakeGame(target=(4, 5))
    real_click = gg.click_cell

    def click_and_vanish(driver, cell):
        real_click(driver, cell)
        driver.present = False

    monkeypatch.setattr(gg, "click_cell", click_and_vanish)

    assert gg.play_grid_game(game) is False
    assert "katosi" in caplog.text
