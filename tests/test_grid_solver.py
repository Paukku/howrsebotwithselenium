# Target: tests/test_grid_solver.py
"""Tests for the solver of the grid game (no browser needed)."""

import functools

import pytest

from actions.divines import grid_solver as gs
from actions.divines.grid_solver import Hint

COLUMNS, ROWS = 6, 7  # the real game
MOVES = 6  # the real game allows six clicks


def play(target, columns=COLUMNS, rows=ROWS, moves=MOVES, hints=None):
    """Plays the game against a reward in `target`. Returns the clicks that were made."""
    hints = dict(hints or {})
    clicks = []
    while True:
        cell = gs.choose_click(columns, rows, hints, moves - len(hints))
        clicks.append(cell)
        hint = gs.hint_for(cell, target)
        if hint == Hint.FOUND:
            return clicks
        hints[cell] = hint


@functools.lru_cache(maxsize=None)
def every_game():
    """The clicks of a game against every possible reward cell, played once for all tests."""
    return {target: tuple(play(target)) for target in gs.all_cells(COLUMNS, ROWS)}


# --- the hints, the way the real game showed them

# In the real game the reward was in column 1, row 3. Red was at (1, 2), and orange at (1, 1) and (3, 2).
REWARD = (1, 3)


def test_the_hints_of_a_real_game():
    assert gs.hint_for((1, 2), REWARD) == Hint.VERY_CLOSE
    assert gs.hint_for((1, 1), REWARD) == Hint.CLOSE
    assert gs.hint_for((3, 2), REWARD) == Hint.CLOSE  # two columns and one row away
    assert gs.hint_for(REWARD, REWARD) == Hint.FOUND


def test_a_diagonal_neighbour_is_very_close():
    assert gs.hint_for((2, 4), REWARD) == Hint.VERY_CLOSE
    assert gs.hint_for((0, 2), REWARD) == Hint.VERY_CLOSE


def test_three_or_more_away_is_far():
    assert gs.hint_for((4, 3), REWARD) == Hint.FAR
    assert gs.hint_for((5, 6), REWARD) == Hint.FAR


# --- where the reward can still be


def test_at_the_start_the_reward_can_be_anywhere():
    assert len(gs.possible_targets(COLUMNS, ROWS, {})) == COLUMNS * ROWS == 42


def test_the_hints_of_the_real_game_point_to_the_reward():
    hints = {(1, 2): Hint.VERY_CLOSE, (1, 1): Hint.CLOSE, (3, 2): Hint.CLOSE}

    assert gs.possible_targets(COLUMNS, ROWS, hints) == (REWARD,)


def test_a_clicked_cell_is_never_a_possible_target():
    hints = {(2, 2): Hint.FAR}

    assert (2, 2) not in gs.possible_targets(COLUMNS, ROWS, hints)


def test_hints_that_cannot_all_be_true_are_an_error():
    hints = {(0, 0): Hint.VERY_CLOSE, (5, 6): Hint.VERY_CLOSE}  # the corners cannot both be next to it

    with pytest.raises(ValueError):
        gs.choose_click(COLUMNS, ROWS, hints, 4)


# --- the guarantee


def test_the_reward_is_found_within_five_clicks_wherever_it_is():
    clicks_needed = {target: len(clicks) for target, clicks in every_game().items()}

    assert max(clicks_needed.values()) <= 5  # the game allows six: one is spare
    assert len(clicks_needed) == 42


def test_the_solver_does_not_beat_the_best_possible_worst_case_by_luck():
    # The best possible worst case for this game is five clicks, so five is needed somewhere
    assert max(len(clicks) for clicks in every_game().values()) == 5


def test_no_cell_is_clicked_twice():
    for clicks in every_game().values():
        assert len(clicks) == len(set(clicks))


def test_the_same_situation_always_gives_the_same_click():
    assert gs.choose_click(COLUMNS, ROWS, {}, MOVES) == gs.choose_click(COLUMNS, ROWS, {}, MOVES)


def test_a_game_that_was_started_earlier_is_continued_within_the_same_guarantee():
    # Two clicks were made before the bot started, for example by hand
    for target in gs.all_cells(COLUMNS, ROWS):
        if gs.hint_for((2, 2), target) == Hint.FOUND:
            continue
        first = {(2, 2): gs.hint_for((2, 2), target)}
        second_cell = next(c for c in gs.all_cells(COLUMNS, ROWS) if c not in first and c != target)
        hints = {**first, second_cell: gs.hint_for(second_cell, target)}

        clicks = play(target, hints=hints)

        assert len(hints) + len(clicks) <= MOVES


def test_with_too_few_clicks_left_the_cell_that_narrows_it_down_most_is_clicked():
    # Two clicks cannot always find the reward, so no click can promise it. Then the cell is
    # the one that leaves the fewest possible targets in the worst case.
    cells = gs.all_cells(COLUMNS, ROWS)

    def worst_group(cell):
        groups = {}
        for target in cells:
            if target != cell:
                groups.setdefault(gs.hint_for(cell, target), []).append(target)
        return max(len(group) for group in groups.values())

    cell = gs.choose_click(COLUMNS, ROWS, {}, moves_left=2)

    assert worst_group(cell) == min(worst_group(c) for c in cells)


def test_the_last_click_goes_to_a_cell_where_the_reward_can_be():
    hints = {(2, 2): Hint.FAR, (2, 5): Hint.FAR, (4, 4): Hint.FAR, (0, 0): Hint.FAR}
    candidates = gs.possible_targets(COLUMNS, ROWS, hints)

    assert gs.choose_click(COLUMNS, ROWS, hints, moves_left=1) in candidates


def test_a_known_reward_is_clicked_at_once():
    hints = {(1, 2): Hint.VERY_CLOSE, (1, 1): Hint.CLOSE, (3, 2): Hint.CLOSE}

    assert gs.choose_click(COLUMNS, ROWS, hints, 3) == REWARD


@pytest.mark.parametrize("columns, rows", [(4, 4), (5, 5), (6, 6)])
def test_other_grid_sizes_work_too(columns, rows):
    for target in gs.all_cells(columns, rows):
        clicks = play(target, columns, rows, moves=20)
        assert clicks[-1] == target