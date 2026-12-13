import logging
import time

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from utils.random_time import sleep

logger = logging.getLogger(__name__)

POPUP_ERROR = (By.CSS_SELECTOR, "td.errorContent")
# The close control of a popup. It is not necessarily a <button>, so any element counts: one
# whose class has popupview__close, or one with "close" in its class inside a popupview.
POPUP_CLOSE = (
    By.CSS_SELECTOR,
    "[class*='popupview__close'], [class*='popupview'] [class*='close']",
)
ERROR_ICON = "./preceding-sibling::td[contains(@class, 'errorsBox-icon')]//a"
CLOSE_LIKE = "[class*='close']"


def short_reason(error):
    """First line of a Selenium error, enough to see what blocked a click."""
    text = str(error).strip()
    return (text.splitlines()[0] if text else type(error).__name__)[:300]


def find_error_popup(driver, timeout=1):
    """Return the visible Howrse error message element, or None."""
    try:
        return WebDriverWait(driver, timeout).until(
            EC.visibility_of_element_located(POPUP_ERROR)
        )
    except TimeoutException:
        return None


def error_is_gone(driver, timeout=2):
    try:
        WebDriverWait(driver, timeout).until(EC.invisibility_of_element_located(POPUP_ERROR))
    except TimeoutException:
        return False
    return True


def find_close_control(popup, levels=5):
    """Look for a visible close control around the error text, nearest container first."""
    container = popup
    for _ in range(levels):
        try:
            container = container.find_element(By.XPATH, "..")
        except WebDriverException:
            return None  # reached the top of the page
        for control in container.find_elements(By.CSS_SELECTOR, CLOSE_LIKE):
            if control.is_displayed():
                return control
    return None


def click_popup_close_button(driver, popup):
    buttons = [b for b in driver.find_elements(*POPUP_CLOSE) if b.is_displayed()]
    if not buttons:
        raise LookupError("no popup close button")
    # The popup that was opened last is the topmost one
    driver.execute_script("arguments[0].click();", buttons[-1])


def click_nearby_close_control(driver, popup):
    control = find_close_control(popup)
    if control is None:
        raise LookupError("no close control near the message")
    driver.execute_script("arguments[0].click();", control)


def press_escape(driver, popup):
    ActionChains(driver).send_keys(Keys.ESCAPE).perform()


def click_error_icon(driver, popup):
    icon = popup.find_element(By.XPATH, ERROR_ICON)
    driver.execute_script("arguments[0].click();", icon)


# The ways to close the message, in the order they are tried
DISMISSALS = [
    ("popup close button", click_popup_close_button),
    ("close control near the message", click_nearby_close_control),
    ("escape key", press_escape),
    ("error icon", click_error_icon),
]


def describe_error_box(driver, popup):
    """HTML around the error message, to see how it could be closed."""
    return driver.execute_script(
        "let e = arguments[0];"
        "for (let i = 0; i < 5 && e.parentElement; i++) e = e.parentElement;"
        "return e.outerHTML.slice(0, 2000);",
        popup,
    )


def close_error_popup(driver, timeout=1):
    """Close a Howrse error message if one is shown. Returns its text, or None.

    Several ways to close it are tried in turn, and the page is reloaded as a last
    resort. If the message cannot be closed at all, the error contains the HTML
    around it so that the right way to close it can be found.
    """
    popup = find_error_popup(driver, timeout)
    if popup is None:
        return None

    message = popup.text.strip() or "(ei tekstiä)"
    logger.warning("Howrse-virheilmoitus: %s", message)

    for name, dismiss in DISMISSALS:
        try:
            dismiss(driver, popup)
        except (LookupError, WebDriverException):
            continue  # this way does not exist on this page, try the next one
        if error_is_gone(driver):
            logger.info("Virheilmoitus suljettu: %s", name)
            return message

    driver.refresh()
    if error_is_gone(driver, timeout=10):
        logger.info("Virheilmoitus suljettu lataamalla sivu uudelleen")
        return message

    try:
        html = describe_error_box(driver, popup)
    except WebDriverException:
        html = "(HTML:ää ei saatu luettua)"
    raise RuntimeError(f"Virheilmoitusta ei saatu suljettua: {message}\n{html}")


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
            except (ElementClickInterceptedException, StaleElementReferenceException) as error:
                logger.warning("Klikkaus ei onnistunut, yritetään uudelleen: %s", short_reason(error))
            else:
                sleep()
                message = close_error_popup(driver)
                if message:
                    logger.warning("%s: ilmoittautuminen epäonnistui: %s", name, message)
                    return False
                return True
        elif not retry:
            logger.info("%s-kilpailua ei löytynyt: skipataan", name)
            return False

        if time.monotonic() >= deadline:
            logger.warning("%s-kilpailua ei löytynyt %s sekunnissa: lopetetaan", name, max_wait)
            return False
        sleep()


def competition(driver, amount, selectors, name, retry=True, max_wait=60):
    """Enter a competition `amount` times. Returns how many entries went through.

    selectors are CSS selectors in order of preference. The old version waited
    for a missing competition forever, max_wait limits that wait.
    """
    done = 0
    for i in range(amount):
        logger.info("%s %d/%d", name, i + 1, amount)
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