"""Deciding how to make a horse western (target: actions/training/specialisation_plan.py).

Pure Python, no browser. The goal is a horse that is specialised in western riding and has
its gear on. Each call decides only the next step, so that the state can be read again
after every step instead of trusting what a step was expected to do.
"""

from dataclasses import dataclass
from enum import Enum


class Step(Enum):
    EQUIP_CLASSIC = "equip_classic"  # specialises to classic first if needed, then equips
    CHANGE_TO_WESTERN = "change_to_western"  # a classic horse becomes western
    SPECIALISE_WESTERN = "specialise_western"  # a horse that is not specialised becomes western
    EQUIP_WESTERN = "equip_western"


@dataclass(frozen=True)
class Next:
    step: Step | None = None
    ready: bool = False
    question: str | None = None  # set when the situation is unclear and somebody has to decide


GEAR_PARTS = ("saddle", "pad", "bridle")
GEAR_NAMES = {"saddle": "satula", "pad": "satulahuopa", "bridle": "suitset"}


def classify_gear(items):
    """What kind of gear a stable offers: "classic", "western", or None when unclear.

    items maps saddle, pad and bridle to "classic", "western", "unknown" or nothing (not
    offered). The stable counts as offering a kind only when all three parts are of it.
    """
    styles = {items.get(part) for part in GEAR_PARTS}
    if styles == {"classic"}:
        return "classic"
    if styles == {"western"}:
        return "western"
    return None


def describe_gear(items):
    """The gear of a stable in words, for a question to the user."""
    return ", ".join(f"{GEAR_NAMES[part]}: {items.get(part) or 'puuttuu'}" for part in GEAR_PARTS)


def next_step(specialization, equipped, gear):
    """Decide the next step.

    specialization is "classic", "western" or None, equipped says whether the gear is on, and
    gear is what the stable offers: "classic", "western" or None (nothing or unclear).
    """
    if specialization == "western":
        if equipped:
            return Next(ready=True)
        if gear == "western":
            return Next(step=Step.EQUIP_WESTERN)
        return Next(
            question="Hevonen on erikoistunut länkkään ilman varusteita, eikä tallissa ole "
            "länkkävarusteita (satula, satulahuopa ja suitset)"
        )

    if specialization == "classic":
        if equipped:
            return Next(step=Step.CHANGE_TO_WESTERN)
        if gear == "classic":
            return Next(step=Step.EQUIP_CLASSIC)  # the next round changes it to western
        if gear == "western":
            return Next(step=Step.CHANGE_TO_WESTERN)  # the next round equips the western gear
        return Next(
            question="Hevonen on erikoistunut klassiseen ilman varusteita, eikä tallista saa "
            "selviä varusteita (satula, satulahuopa ja suitset)"
        )

    # not specialised
    if gear == "classic":
        return Next(step=Step.EQUIP_CLASSIC)  # specialises to classic, equips; then to western
    if gear == "western":
        return Next(step=Step.SPECIALISE_WESTERN)  # the next round equips the western gear
    return Next(
        question="Hevonen ei ole erikoistunut, eikä tallista saa selviä varusteita "
        "(satula, satulahuopa ja suitset)"
    )