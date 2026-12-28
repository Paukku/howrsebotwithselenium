from actions.care.care_utils import click_button_by_id, click_required_button_by_id

# Skill name -> the word the horse page uses in its element ids:
#   label cell:      f"{word}Label"            (e.g. enduranceLabel)
#   training button: f"training-{word}-submit" (e.g. training-endurance-submit)
# The order of this dict is the order in which skills are trained.
SKILLS = {
  "kestävyys": "endurance",
  "nopeus": "vitesse",
  "koulu": "dressage",
  "ravi": "trot",
  "laukka": "galop",
  "este": "saut",
}


def forest_walk(driver):
  click_required_button_by_id(driver, "boutonBalade-foret")
  click_button_by_id(driver, "boutonBalade-foret-rainbow")  # not always there


def mountain_walk(driver):
  click_required_button_by_id(driver, "boutonBalade-montagne")


def beach_walk(driver):
  click_required_button_by_id(driver, "boutonBalade-plage")


def select_auto_training(driver, training):
  if training not in SKILLS:
    raise ValueError(f"Tuntematon koulutus: {training}")
  # Raises TimeoutException naming the button if it is missing, for example when the
  # training is already finished, instead of skipping it silently.
  click_required_button_by_id(driver, f"training-{SKILLS[training]}-submit")
