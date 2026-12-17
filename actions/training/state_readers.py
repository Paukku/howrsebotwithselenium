"""Functions that read a horse's state from its page (target: actions/training/state_readers.py).

Call them after the horse page has loaded (for example after get_horse_age).
Already existing readers that can be reused as they are:
  - specialisation:      actions.care.care_actions.get_specialization
"""

import re

from selenium.webdriver.common.by import By

from actions.care.care_actions import EQUIP_LINK, get_specialization
from actions.training.horse_decision import usable_competitions
from actions.training.training import SKILLS


def get_incomplete_skills(driver):
    """Return the skills that are not at their maximum yet, in training order.

    This is about the skill itself, not about training: a skill can be below its
    maximum because the horse still lacks walks or competitions. A skill at its
    maximum ("dark") has the CSS class "complete" on its label cell in the skills
    table. Do NOT use this to decide what to train, use get_trainable_skills.
    """
    incomplete = []
    for skill, word in SKILLS.items():
        classes = driver.find_element(By.ID, f"{word}Label").get_attribute("class") or ""
        if "complete" not in classes.split():
            incomplete.append(skill)
    return incomplete


def get_trainable_skills(driver):
    """Return the skills whose training is not finished yet, in training order.

    The training summary table shows a training button only for trainings that
    are not finished ("Koulutus on päättynyt!" rows have no button).
    """
    return [
        skill
        for skill, word in SKILLS.items()
        if driver.find_elements(By.ID, f"training-{word}-submit")
    ]


def is_specialised(driver):
    return get_specialization(driver) is not None


def is_equipped(driver):
    """The horse counts as equipped when the 'Varusta hevonen' link is not shown."""
    return not driver.find_elements(*EQUIP_LINK)


WALK_BUTTONS = {
    "forest": "boutonBalade-foret",
    "mountain": "boutonBalade-montagne",
}

# Text that appears in the walk button's tooltip only while the walk still
# gives skill points. Candidates so far: "gains" or "<b>+</b>". Confirm with
# the tooltip of a horse that has walks left and one that has none.
WALK_LEFT_MARKER = "gains"


def walks_left(driver, walk):
    """True if the walk ("forest" or "mountain") still gives skill points."""
    buttons = driver.find_elements(By.ID, WALK_BUTTONS[walk])
    if not buttons:
        return False
    tooltip = buttons[0].get_attribute("data-tooltip") or ""
    return WALK_LEFT_MARKER in tooltip


# The center box on the horse page shows the stable the horse is in. The link
# with the stable's name has a class that tells the location.
STABLE_LOCATIONS = {
    "centerLocalisationForet": "forest",
    "centerLocalisationMontagne": "mountain",
}


def get_stable(driver):
    """Return "forest", "mountain", "other", or None if the horse is not in a center.

    HorseState.in_center is simply get_stable(driver) is not None.
    """
    links = driver.find_elements(By.CSS_SELECTOR, "#center-tab-main a.centerLocalisation")
    if not links:
        return None
    classes = (links[0].get_attribute("class") or "").split()
    for css_class, stable in STABLE_LOCATIONS.items():
        if css_class in classes:
            return stable
    return "other"


# The "Edut" row of the center box lists the free gear as images, for example
# ".../selle-classique-3x_v123.png" (saddle), "tapis-..." (saddle pad), "bride-..." (bridle).
# The word after the part tells the style: classique or western. Any other word is "unknown",
# so that gear that is not recognised is never taken for classic or western.
GEAR_PART_WORDS = {"selle": "saddle", "tapis": "pad", "bride": "bridle"}
GEAR_STYLES = {"classique": "classic", "western": "western"}
GEAR_IMAGES = ", ".join(
    f"#center-tab-main img[src*='{word}-']" for word in GEAR_PART_WORDS
)


def get_stable_gear_items(driver):
    """What gear the stable offers: {"saddle": "classic", "pad": ..., "bridle": ...}.

    A part that the stable does not offer is missing. A style that is not recognised is "unknown".
    """
    items = {}
    for image in driver.find_elements(By.CSS_SELECTOR, GEAR_IMAGES):
        match = re.search(r"(selle|tapis|bride)-([a-z]+)-", image.get_attribute("src") or "")
        if match:
            part = GEAR_PART_WORDS[match.group(1)]
            items.setdefault(part, GEAR_STYLES.get(match.group(2), "unknown"))
    return items


# Tooltip of a quick competition link, as text:
#   Kesto: <b>2 t</b><br/>Nopeus: <strong>+</strong><strong dir="ltr">13,04</strong><br/>...
# A competition that gives no skill points only shows the "Kesto" (duration) line.
SKILL_GAIN = re.compile(r"([^<>:]+):\s*<strong>\+</strong>\s*<strong[^>]*>([\d.,]+)</strong>")


def parse_competition_gains(tooltip):
    """'Nopeus: +13,04 ...' -> {"Nopeus": 13.04}; empty dict if no skill gains."""
    return {
        name.strip(): float(value.replace(",", "."))
        for name, value in SKILL_GAIN.findall(tooltip)
    }


def get_competition_gains(driver):
    """Return {competition: {skill: gain}} for the quick competitions of the horse.

    The key is the link's class without the "competition-" prefix, for example
    "barrel" or "trail-class". A competition without skill gains has an empty dict.
    """
    gains = {}
    for link in driver.find_elements(By.CSS_SELECTOR, "#competition a.action"):
        if not link.is_displayed():
            continue  # for example the rainbow variant on days when it is not active
        classes = (link.get_attribute("class") or "").split()
        name = next((c for c in classes if c.startswith("competition-")), None)
        if name:
            tooltip = link.get_attribute("data-tooltip") or ""
            gains[name.removeprefix("competition-")] = parse_competition_gains(tooltip)
    return gains


def usable_competition_gains(driver):
    """The gains of the competitions this horse is allowed to enter.

    A western horse only enters trail and reining, see usable_competitions.
    """
    return usable_competitions(get_competition_gains(driver), get_specialization(driver))


def can_compete_for_skills(driver):
    """Specialised, equipped and at least one competition it enters gives skill points."""
    return (
        is_specialised(driver)
        and is_equipped(driver)
        and any(usable_competition_gains(driver).values())
    )