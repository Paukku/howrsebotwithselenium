"""Training run for many horses (target: actions/training/train_horses.py)."""

import logging

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from actions.care.care_actions import (
    feeding,
    give_carrot,
    give_water,
    grooming,
    sleeping,
    stroke,
)
from actions.care.care_utils import AGE_CELL, get_energy, get_horse_age, set_automates
from actions.care.center import check_done_stable, check_max_price, move_to_stable
from actions.competitions.compete import run_compete
from actions.training.horse_decision import (
    Action,
    HorseState,
    age_in_months,
    plan_horse,
)
from actions.training.state_readers import (
    can_compete_for_skills,
    get_incomplete_skills,
    get_trainable_skills,
    get_stable,
    walks_left,
)
from actions.training.training import forest_walk, mountain_walk, select_auto_training
from utils.random_time import short_sleep as sleep
from utils.waits import click_when_ready

logger = logging.getLogger(__name__)

# These trainings need a full energy bar, so the horse gets a carrot first
CARROT_SKILLS = {"ravi", "laukka", "este"}
NEXT_HORSE_BUTTON = (By.ID, "nav-next")


def run_training(driver, amount, horse_id, feed, done_stable, stable_max_price):
    """Train `amount` horses, one action per horse, starting from horse_id.

    The horses are expected to be in age order (youngest first), so the run
    ends at the first horse that is 24y10m or older.

    done_stable is the training.done_stable setting: the owner of the reserved stable
    that fully trained horses go to, for how many days, and the most the bot may pay
    for one place in equus (max_price). An optional budget is the most it may spend
    in the whole run, on the done stable and on the saved searches together.

    stable_max_price is the most one place of the saved searches (forest, mountain) may
    cost in equus, 0 = free only. The bot never pays more than what these allow.

    Returns the number of horses that were processed.
    """
    amount = int(amount)
    check_max_price(stable_max_price, "training.stable_max_price")
    check_done_stable(done_stable)  # a bad setting stops the run before anything is done
    budget = done_stable.get("budget")
    spent = 0

    driver.get("http://www.howrse.fi/elevage/chevaux/")
    sleep()

    driver.get(f"https://www.howrse.fi/elevage/chevaux/cheval?id={horse_id}")
    sleep()
    set_automates(driver, "walk", enabled=True)
    set_automates(driver, "training", enabled=True)
    set_automates(driver, "competition", enabled=True)

    try:
        for i in range(amount):
            logger.info("=== Koulutus %d/%d ===", i + 1, amount)
            state = read_state(driver)
            logger.info(
                "Tila: %s | ikä %d kk | energia %d | koulutettavat: %s | alle maksimin: %s",
                driver.current_url,
                state.age_months,
                state.energy,
                state.trainable_skills,
                state.incomplete_skills,
            )
            plan = plan_horse(state)
            logger.info(
                "Suunnitelma: %s, talli: %s, taito: %s", plan.action.value, plan.move_to, plan.skill
            )

            if plan.action == Action.STOP:
                logger.info(
                    "Koulutus päättyi hevoseen %d/%d (24y10m): käsiteltiin %d hevosta", i + 1, amount, i
                )
                return i

            if plan.move_to == "done" and budget is not None:
                if spent + done_stable["max_price"] > budget:
                    logger.warning(
                        "Equus-budjetti %d ei riitä seuraavaan paikkaan (enintään %d): "
                        "lopetetaan hevoseen %d/%d, käsiteltiin %d hevosta",
                        budget,
                        done_stable["max_price"],
                        i + 1,
                        amount,
                        i,
                    )
                    return i

            if plan.move_to:
                # One place never costs more than stable_max_price, nor more than the budget has left
                search_cap = stable_max_price
                if budget is not None:
                    search_cap = min(stable_max_price, max(budget - spent, 0))
                spent += move_to_stable(
                    driver,
                    plan.move_to,
                    done_stable=done_stable,
                    search_max_price=search_cap,
                )

            grooming(driver)
            run_action(driver, plan)
            give_water(driver)
            feeding(driver, feed=feed)
            check_energy(driver)
            sleeping(driver)

            if i < amount - 1:
                go_to_next_horse(driver)

        return amount
    finally:
        logger.info("Equusta käytetty tämän ajon aikana: %d", spent)


def go_to_next_horse(driver):
    """Click 'next horse' and wait until the new horse's page has replaced the old one.

    Without this the next read_state can still see the previous horse's page.
    """
    old_url = driver.current_url
    old_cell = driver.find_element(*AGE_CELL)
    click_when_ready(driver, NEXT_HORSE_BUTTON)
    WebDriverWait(driver, 15).until(
        lambda d: d.current_url != old_url or EC.staleness_of(old_cell)(d)
    )


def read_state(driver):
    """Read everything plan_horse needs from the horse page."""
    # get_horse_age waits for the page, so the other readers can run right after it
    age = get_horse_age(driver)
    stable = get_stable(driver)
    return HorseState(
        age_months=age_in_months(age),
        energy=get_energy(driver),
        in_center=stable is not None,
        stable=stable,
        forest_walks_left=walks_left(driver, "forest"),
        mountain_walks_left=walks_left(driver, "mountain"),
        incomplete_skills=get_incomplete_skills(driver),
        trainable_skills=get_trainable_skills(driver),
        can_compete_for_skills=can_compete_for_skills(driver),
    )


def run_action(driver, plan):
    if plan.action == Action.CARE_ONLY:
        logger.info("Energiaa alle 50 %%: vain hoito ja ruokinta")
    elif plan.action == Action.FOREST_WALKS:
        forest_walk(driver)
    elif plan.action == Action.MOUNTAIN_WALKS:
        mountain_walk(driver)
    elif plan.action == Action.TRAIN_SKILL:
        train_skill(driver, plan.skill)
    elif plan.action == Action.COMPETE:
        run_compete(driver)
    else:
        raise ValueError(f"Tuntematon toiminto: {plan.action}")


def train_skill(driver, skill):
    if skill in CARROT_SKILLS:
        check_need_carrot(driver)
    select_auto_training(driver, skill)


def check_need_carrot(driver):
    if get_energy(driver) < 99:
        give_carrot(driver)


def check_energy(driver):
    if get_energy(driver) < 20:
        stroke(driver)