"""Playing the grid game of the Sherlock Holmes and space divines (target: actions/care/grid_game.py).

The page shows a grid of cells (#grid-game). A click on a hidden cell shows a red, orange or
blue hint, or the reward. The game allows six clicks.
"""

import logging
from dataclasses import dataclass, field

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from actions.divines.grid_solver import Hint, choose_click
from utils.waits import click_when_ready

logger = logging.getLogger(__name__)

# The whole grid in one call: [class, column, row] for every cell. Reading the cells one
# attribute at a time would take a round trip to the browser for each of them.
READ_CELLS_SCRIPT = (
    "return Array.from(document.querySelectorAll('#grid-game .grid-game__cell'))"
    ".map(cell => [cell.className, cell.dataset.column, cell.dataset.row]);"
)
MOVES = 6  # the clicks that the game allows

HIDDEN = "grid-game__cell--hidden"
REWARD = "grid-game__cell--reward"
CLICKABLE = "cursor-pointer"  # a hidden cell that can be clicked has this, after the game it does not
HINT_CLASSES = {
    "grid-game__cell--very-close": Hint.VERY_CLOSE,  # red
    "grid-game__cell--close": Hint.CLOSE,  # orange
}


@dataclass
class GridState:
    columns: int
    rows: int
    hints: dict = field(default_factory=dict)  # clicked cell -> Hint
    reward: tuple | None = None  # the cell of the reward, once it is found
    clickable: int = 0  # how many hidden cells can still be clicked


def cell_classes(element):
    return (element.get_attribute("class") or "").split()


def hint_of(classes):
    """The hint a revealed cell shows. Anything that is not red or orange is blue (far)."""
    for css_class, hint in HINT_CLASSES.items():
        if css_class in classes:
            return hint
    logger.debug("Ruudun luokat (oletetaan sinisiksi eli kaukana): %s", classes)
    return Hint.FAR


def read_grid(driver):
    """Read the grid from the page. Returns None when the page has no grid game."""
    cells = driver.execute_script(READ_CELLS_SCRIPT)
    if not cells:
        return None

    state = GridState(columns=0, rows=0)
    for class_name, column, row in cells:
        cell = (int(column), int(row))
        state.columns = max(state.columns, cell[0] + 1)
        state.rows = max(state.rows, cell[1] + 1)
        classes = class_name.split()
        if REWARD in classes:
            state.reward = cell
        elif HIDDEN in classes:
            if CLICKABLE in classes:
                state.clickable += 1
        else:
            state.hints[cell] = hint_of(classes)
    return state


def click_cell(driver, cell):
    """Click a cell and wait until it shows its hint (or the reward).

    Raises TimeoutException if the game does not answer.
    """
    column, row = cell
    locator = (By.ID, f"grid-game-{column}-{row}")
    click_when_ready(driver, locator)
    WebDriverWait(driver, 10).until(lambda d: HIDDEN not in cell_classes(d.find_element(*locator)))


def play_grid_game(driver, moves=MOVES):
    """Play the game until the reward is found or the clicks run out.

    Continues a game that was started earlier. Returns True if the reward was found, and
    False if there is no game on the page or the reward was not found. A game that does not
    answer a click is logged as an error and does not stop the run.
    """
    state = read_grid(driver)
    if state is None:
        logger.debug("Sivulla ei ole ruudukkopeliä")
        return False
    if state.reward:
        logger.info("Ruudukkopelin palkinto on jo löydetty")
        return True
    if not state.clickable:
        # The game can be played once a day, so this is the normal case on later runs
        logger.info("Ruudukkopeli on jo pelattu tänään: ei klikattavia ruutuja")
        return False

    while True:
        moves_left = moves - len(state.hints)
        if moves_left <= 0 or not state.clickable:
            logger.warning(
                "Ruudukkopeli päättyi ilman palkintoa (%d siirtoa käytetty)", len(state.hints)
            )
            return False

        cell = choose_click(state.columns, state.rows, state.hints, moves_left)
        logger.info("Ruudukkopeli: klikataan %s, siirtoja jäljellä %d", cell, moves_left)
        clicks_before = len(state.hints)
        try:
            click_cell(driver, cell)
        except TimeoutException:
            logger.error("Ruudukkopeli ei vastannut klikkaukseen %s", cell, exc_info=True)
            return False

        state = read_grid(driver)
        if state is None:
            logger.warning("Ruudukkopeli katosi sivulta kesken pelin")
            return False
        if state.reward:
            logger.info("Ruudukkopelin palkinto löytyi %d siirrolla", len(state.hints) + 1)
            return True
        if len(state.hints) <= clicks_before:
            logger.warning("Klikkaus ei muuttanut ruudukkoa: lopetetaan, ettei samaa ruutua klikata loputtomiin")
            return False