"""Solver for the grid game of the Sherlock Holmes and space divines (target: actions/care/grid_solver.py).

Pure Python, no browser. A reward is hidden in one cell of the grid. Clicking a cell shows how
far it is from the reward, measured in rings around it, where a diagonal step counts like any
other step: red is 1 away, orange is 2 away, blue is 3 or more. Clicking the reward wins.
"""

import functools
from enum import IntEnum


class Hint(IntEnum):
    FOUND = 0
    VERY_CLOSE = 1  # red
    CLOSE = 2  # orange
    FAR = 3  # blue


def hint_for(cell, target):
    """The hint that a click on `cell` shows when the reward is in `target`."""
    distance = max(abs(cell[0] - target[0]), abs(cell[1] - target[1]))
    return Hint(min(distance, Hint.FAR))


def all_cells(columns, rows):
    return tuple((column, row) for row in range(rows) for column in range(columns))


def possible_targets(columns, rows, hints):
    """The cells where the reward can still be, given the hints of the clicks so far.

    hints maps each clicked cell to the hint it showed. A clicked cell is never a possible
    target: the hint that it showed was not "found", and a click on the target itself is "found".
    """
    return tuple(
        cell
        for cell in all_cells(columns, rows)
        if all(hint_for(clicked, cell) == hint for clicked, hint in hints.items())
    )


def _outcomes(cell, candidates):
    groups = {}
    for target in candidates:
        groups.setdefault(hint_for(cell, target), []).append(target)
    return groups


def _preference(cell, candidates):
    """Which cell to try first: the one that leaves the fewest possible targets in the worst case."""
    left = [len(g) for hint, g in _outcomes(cell, candidates).items() if hint != Hint.FOUND]
    return (max(left, default=0), sum(n * n for n in left), cell not in candidates, cell[1], cell[0])


@functools.lru_cache(maxsize=None)
def _can_find(cells, candidates, clicked, budget):
    """True if some way of clicking always finds the reward within `budget` more clicks."""
    if not candidates:
        return True
    if budget <= 0:
        return False
    if len(candidates) == 1:
        return True  # one more click finds it
    if budget == 1:
        return False
    # A click tells at most four things apart (found, red, orange, blue), so `budget` clicks can
    # tell at most 1 + 3 + 9 + ... apart. This settles most impossible cases at once.
    if len(candidates) > (3**budget - 1) // 2:
        return False
    for cell in sorted((c for c in cells if c not in clicked), key=lambda c: _preference(c, candidates)):
        outcomes = _outcomes(cell, candidates)
        if all(
            _can_find(cells, tuple(group), clicked | {cell}, budget - 1)
            for hint, group in outcomes.items()
            if hint != Hint.FOUND
        ):
            return True
    return False


def choose_click(columns, rows, hints, moves_left):
    """The next cell to click.

    If the reward can be found with certainty in the clicks that are left, the cell is one
    that keeps it so, and the fewest clicks that guarantee it are used. Otherwise the cell
    with the best chance is returned.
    """
    cells = all_cells(columns, rows)
    candidates = possible_targets(columns, rows, hints)
    if not candidates:
        raise ValueError("Vihjeet eivät sovi yhteen: palkinto ei voi olla missään ruudussa")
    if len(candidates) == 1 or moves_left <= 1:
        return candidates[0]  # a certain cell, or the only click left

    clicked = frozenset(hints)
    free = sorted((c for c in cells if c not in clicked), key=lambda c: _preference(c, candidates))
    for budget in range(2, moves_left + 1):
        for cell in free:
            outcomes = _outcomes(cell, candidates)
            if all(
                _can_find(cells, tuple(group), clicked | {cell}, budget - 1)
                for hint, group in outcomes.items()
                if hint != Hint.FOUND
            ):
                return cell
    return free[0]