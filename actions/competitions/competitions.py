"""Competitions (target: actions/competitions/competitions.py)."""

import logging
import time

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from utils.random_time import sleep

logger = logging.getLogger(__name__)


POPUP_ERROR = (By.CSS_SELECTOR, "td.errorContent")
POPUP_CLOSE = (
    By.CSS_SELECTOR,
    "[class*='popupview__close'], [class*='popupview'] [class*='close']",
)
ERROR_ICON = "./preceding-sibling::td[contains(@class, 'errorsBox-icon')]//a"
CLOSE_LIKE = "[class*='close']"


def close_error_popup(driver, timeout=1):
    """Close a Howrse error popup if one is shown. Returns its message, or None."""
    try:
        popup = WebDriverWait(driver, timeout).until(
            EC.visibility_of_element_located(POPUP_ERROR)
        )
    except TimeoutException:
        return None

    message = popup.text.strip() or "(ei tekstiä)"
    logger.warning(f"Howrse-virheilmoitus: {message}")

    close_buttons = [b for b in driver.find_elements(*POPUP_CLOSE) if b.is_displayed()]
    if not close_buttons:
        raise RuntimeError(f"Virheilmoituksen sulkunappia ei löytynyt: {message}")

    # The popup that was opened last is the topmost one
    driver.execute_script("arguments[0].click();", close_buttons[-1])
    try:
        WebDriverWait(driver, 2).until(EC.invisibility_of_element_located(POPUP_ERROR))
    except TimeoutException as error:
        raise RuntimeError(f"Virheilmoitus ei sulkeutunut: {message}") from error
    return message


def find_visible(driver, selectors):
    """Return the first displayed element, trying the selectors in order of preference.

    Hidden elements are skipped. find_element would return them, and clicking a
    hidden element fails.
    """
    for selector in selectors:
        for element in driver.find_elements(By.CSS_SELECTOR, selector):
            try:
                if element.is_displayed():
                    return element
            except StaleElementReferenceException:
                continue
    return None


def click_competition(driver, selectors, name, retry=True, max_wait=60):
    """Click the first visible competition link. Returns True if the entry went through.

    An open error popup blocks the page, so it is closed before every click. An
    error popup that appears after the click means the entry failed.
    """
    deadline = time.monotonic() + max_wait
    while True:
        close_error_popup(driver)

        button = find_visible(driver, selectors)
        if button is not None:
            try:
                button.click()
            except (ElementClickInterceptedException, StaleElementReferenceException):
                logger.warning("Klikkaus ei onnistunut, yritetään uudelleen")
            else:
                sleep()
                message = close_error_popup(driver)
                if message:
                    logger.warning(f"{name}: ilmoittautuminen epäonnistui: {message}")
                    return False
                return True
        elif not retry:
            logger.warning(f"{name}-kilpailua ei löytynyt: skipataan")
            return False

        if time.monotonic() >= deadline:
            logger.warning(f"{name}-kilpailua ei löytynyt {max_wait} sekunnissa: lopetetaan")
            return False
        sleep()


def competition(driver, amount, selectors, name, retry=True, max_wait=60):
    """Enter a competition `amount` times. Returns how many entries went through.

    selectors are CSS selectors in order of preference. The old version waited
    for a missing competition forever, max_wait limits that wait.
    """
    done = 0
    for i in range(amount):
        logger.info(f"{name} {i + 1}/{amount}")
        if not click_competition(driver, selectors, name, retry, max_wait):
            break
        done += 1
    return done


def make_competition(css_name, label):
    """Make the function for one competition.

    When a divine's Saturday bonus (half energy cost) is active, the link's name
    gets "-rainbow" appended. That variant is tried first, so nothing has to be
    switched by hand: whichever link is visible is the one that is used.
    """
    selectors = [f"a.competition-{css_name}-rainbow", f"a.competition-{css_name}"]

    def run(driver, amount, **kwargs):
        return competition(driver, amount, selectors, label, **kwargs)

    return run


# Classic
jumping_competition = make_competition("saut", "Estekisa")
cross_competition = make_competition("cross", "Maastokisa")
dressage_competition = make_competition("dressage", "Koulukisa")
trot_competition = make_competition("trot", "Ravikisa")
galop_competition = make_competition("galop", "Laukkakisa")

# Western
barrel_competition = make_competition("barrel", "Tynnyrikisa")
cutting_competition = make_competition("cutting", "Cutting")
trail_competition = make_competition("trail-class", "Trail")
reining_competition = make_competition("reining", "Reining")
western_pleasure_competition = make_competition("western-pleasure", "Western pleasure")