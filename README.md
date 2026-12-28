# HowrseBot

[![CI](https://github.com/Paukku/howrsebotwithselenium/actions/workflows/ci.yml/badge.svg)](https://github.com/Paukku/howrsebotwithselenium/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

A Python / Selenium project that automates repetitive horse-management tasks in the browser game [Howrse](https://www.howrse.com/): daily care, training, competitions and BLUP breeding. It started as a tool for my own use and grew into a modular, configuration-driven project.

The part I am most happy with is how the training run is built: the browser code only reads the page and clicks, while every decision is made by a pure function that is covered by unit tests.

> **Disclaimer:** This is a personal learning and portfolio project, not affiliated with or endorsed by Howrse or its operator. Automating a game may violate its terms of service and can lead to account restrictions. If you run this, you do so at your own risk and only on your own accounts. No credentials or account data are stored in this repository.

## Features

- **Horse care:** feeding, grooming, watering and other daily care actions
- **Training run:** one action per horse (walks, skill training, competitions or the daily task), chosen from the horse's current state
- **Competitions:** training horses are made western (specialisation and gear, see below) and enter trail or reining. The bot checks which of them still gives skill points and enters up to five times in one discipline. Special "rainbow" variants that are only visible on some days are used automatically
- **BLUP workflow:** age-based training schedules per breed, stored as data
- **Stables:** moves horses between stables, including a paid reserved stable with hard limits on the price and the total spending (see below)
- **Divines:** each divine's own tasks and rewards, plus group-specific care routines (see below)
- **Configuration-driven:** accounts and settings live outside the code

> The bot currently targets the **Finnish** version of Howrse, so selectors, breed names and schedule values (for example `"metsätalli"`) match the Finnish UI.

## How the training run works

```mermaid
flowchart LR
    page["Horse page"] --> readers["State readers"]
    readers --> state["HorseState"]
    state --> plan["plan_horse (pure function)"]
    plan --> executor["Executor (Selenium actions)"]
    executor --> page
```

1. **Read:** small reader functions turn the page into a `HorseState` (age, energy, stable, walks left, trainable skills, competition gains, ...).
2. **Decide:** `plan_horse(state)` returns a plan: a stable move (if needed) and exactly one action. It does not touch the browser, so every branch can be unit-tested in milliseconds.
3. **Execute:** the executor runs the plan, then cares for the horse and moves to the next one.

What `plan_horse` decides, in order:

- A horse that is 24y 10m or older ends the run (horses are expected in age order, youngest first).
- A horse with less than 50 % energy is only cared for.
- A horse that is not in a stable is moved to a forest or mountain stable, depending on which walks still give skill points, or to the reserved "done" stable when there is nothing left to train.
- Then one action: walks, training of the first unfinished skill, or competitions. Competitions give 5 entries in one discipline if that still gives skill points, otherwise only the daily task is done.

### Making a horse western

Before a horse competes it has to be specialised in western riding with its gear on. The bot decides one step at a time and reads the page again after each step:

- western with gear on: nothing to do
- classic with gear on: change the specialisation to western
- not specialised: if the stable offers all three parts (saddle, saddle pad and bridle) as classic gear, specialise to classic, equip, then change to western (the gear stays on); if it offers western gear, specialise to western and then equip
- classic or western without gear: the stable's gear of the matching kind is equipped (a classic horse is changed to western after that)
- anything unclear (missing parts, gear that is not recognised) or a step that fails: the horse does not compete, only the daily task is done, and the reason is logged. The bot never stops to ask anything

### Spending limits

The "done" stable is a reserved stable that costs equus (a paid in-game currency). The bot never spends more than the config allows:

- it only clicks the price button for the configured number of days, and stops with an error if that price is above `max_price`
- an optional `budget` limits the total of one run, and the run stops before a place that could exceed it
- every stable except the own one costs equus. This includes the saved stable searches of the training run (forest, mountain) and the wind horse search: the price of the first place is read from its button, and the bot does not click it if it is above `stable_max_price`, or if the price cannot be read
- a place in the account's own stable is free. If it has no place left, the `fallback_stable` of the account is used within its `max_price` and `budget`. With no place anywhere, the horse is cared for without one
- a paid booking is checked afterwards, and the settings are validated before the browser does anything
- the total spent is printed at the end of every run, also after an error

`max_price` and `stable_max_price` are limits for **one place**. `budget` is a limit for the **total**: in training it covers the done stable and the saved searches together, and in the care task it covers one group of horses (one `horses[]` entry).

### Divines

Divines (the game's "supernatural" horses) are listed in `data/divines.json` with their group. What the bot does for a group is written in one place, the `DIVINE_GROUPS` registry in `actions/divines/divines_actions.py`: an `action` done first on the page, a `reward` to claim, a `care` routine and whether the group competes. A test checks that the registry and `divines.json` list exactly the same groups, so a new group (or a typo in a group name) cannot be forgotten. The groups are:

- **Grid game** (Stellar, Sherlock Holmes): a minesweeper-like game with 6 clicks on a 6 x 7 grid. The solver is a pure function that picks a click that always finds the reward within 5 clicks, and the game is played once a day
- **Dragons:** fights a battle with a random action (heal, defend, attack) until the hearts run out, and skips the animation after every round. The page redraws its elements during the animation, so every read and click looks the element up again and a failed round is logged instead of stopping the run
- **Reindeer:** sleigh rides on the slider (two hours first, then the longest possible), full oats, and the walk automation is switched off while reindeer are cared for and back on after them
- **Toy divines and foals:** play with the horse on the play slider. The slider is read from the page (disabled steps, the red error text of the form), and a play the page refuses is retried with a shorter one. The last play of a foal leaves at least 20 % energy
- **Wind horses:** a horse that is too old, or whose walk gives fewer than 5 points an hour, is left alone and still counted as handled. Otherwise the walks that give plus points are taken, by hand for one or two hours and by the walk automation for more, and the storm is started last when the gauge is full
- **Nordic and Space:** the reward is claimed as soon as the gauge is full, then the walks are checked again
- **Gemstones:** one group, so a single horse asks for its own actions in `divines.json`: `"first"` is done before anything else on the page (`"ufo"` for gypse, which is a ufo itself, `"visit_page"` for the sapphire, which waits at the page of a player that changes every day: the bot opens the link and then the horse page again), and `"extra"` is done after the normal care (`"water"`, `"carrot"` or `"ufo"`). The agate and the pearl are not done yet

A horse without a place in its own stable goes to the fallback stable of the account, within its price limits (see below). Wind horses use the stable search "tuulihevoset" instead.

## Getting started

### Requirements

- Python 3.12
- Google Chrome

### Installation

```bash
git clone https://github.com/Paukku/howrsebotwithselenium.git
cd howrsebotwithselenium
pip install -r requirements.txt
```

Selenium 4.6+ downloads the matching browser driver automatically, so no manual driver setup is needed.

### Configuration

1. Copy `.env.example` to `.env` and fill in your credentials.
2. Copy `config.example.json` to `config.json` and edit it (see the reference below).

Both `.env` and `config.json` are listed in `.gitignore`. Never commit them.

### Running

```bash
python main.py                       # run all tasks enabled in config.json
python main.py --task blup care      # run only the given tasks (blup, care, training, quick_care)
python main.py --config other.json   # use a different config file
python main.py -v                    # also show debug messages on the console
```

Tasks always run in a fixed order, and the browser is closed when a run ends or fails.

### Logs

The console shows the progress of a run. Everything, including debug messages, is also written to `logs/howrsebot.log` (rotated, so it never grows without limit). A failed run logs the traceback and saves a screenshot of the page to `logs/`. The equus spent on stable places is logged for every booking and as a total at the end of a run. `logs/` is not committed.

### Configuration reference

```json
{
  "accounts": [
    {
      "name": "your_username",
      "owner": "your_stable_owner",
      "feeding": "automated",
      "fallback_stable": {"owner": "Another Owner", "days": 30, "max_price": 600, "budget": 5000},
      "wind_stable_max_price": 600,
      "horses": [{"id": 12345678, "amount": 1, "skip_feeding": false}]
    }
  ],
  "quick_care": {
    "enabled": false,
    "horse_id": 12345678,
    "amount": 1,
    "owner": "your_stable_owner",
    "feeding": "automated",
    "skip_feeding": true,
    "wind_stable_max_price": 600,
    "fallback_stable": {"owner": "Another Owner", "days": 30, "max_price": 600, "budget": 5000}
  },
  "blup": {
    "enabled": true,
    "horse_id": 12345678,
    "amount": 1,
    "feeding": "automated",
    "own_stable_owner": "your_stable_owner"
  },
  "training": {
    "enabled": true,
    "horse_id": 12345678,
    "amount": 1,
    "feeding": "automated",
    "stable_max_price": 0,
    "done_stable": {"owner": "StableOwner", "days": 3, "max_price": 60, "budget": 120}
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `accounts[].name` | string | yes | Label shown in the output. Login uses the credentials in `.env` |
| `accounts[].owner` | string | yes | Owner of the account's own reserved stable (a free place, booked for 60 days) |
| `accounts[].feeding` | string | no | Feeding mode, for example `"automated"` |
| `accounts[].fallback_stable` | object | no | Used when the own stable has no place. Same fields as `training.done_stable`. Without it only the own stable is tried |
| `accounts[].wind_stable_max_price` | int | no | Most to pay for one place of the wind horse stable search, in equus. Without it no place is searched for wind horses |
| `accounts[].horses[].id` | int | yes | Horse ID |
| `accounts[].horses[].amount` | int | yes | Number of horses |
| `accounts[].horses[].skip_feeding` | bool | no | Skip feeding this horse |
| `quick_care.horse_id`, `quick_care.amount` | int | yes | One run of the care task from this horse, without an account (`owner`, `feeding`, `skip_feeding`, `fallback_stable` and `wind_stable_max_price` work as under `accounts[]`) |
| `blup.enabled`, `training.enabled`, `quick_care.enabled` | bool | yes | Run this section when no `--task` is given. The care task is run when `accounts` is not empty |
| `blup.horse_id`, `training.horse_id` | int | yes | The horse the run starts from |
| `blup.amount`, `training.amount` | int | yes | How many BLUP rounds, or how many horses to train |
| `blup.feeding`, `training.feeding` | string | no | Feeding mode, for example `"automated"` |
| `blup.own_stable_owner` | string | yes | Owner of the reserved stable used by the BLUP task `metsätalli` (a free place, booked for 60 days) |
| `training.done_stable.owner` | string | yes | Owner of the reserved stable for fully trained horses, exactly as in the reserved list |
| `training.done_stable.days` | int | yes | How long to book: 3, 10, 30 or 60 days |
| `training.done_stable.max_price` | int | yes | Most to pay for one place, in equus. `0` means free places only |
| `training.done_stable.budget` | int | no | Most to spend in one run, in equus (including the saved searches). Without it only the per-place limits apply |
| `training.stable_max_price` | int | yes | Most to pay for one place of the forest and mountain searches, in equus. `0` means free places only. There is no default |

`data/divines.json` maps a horse name to `{"group": ..., "rules": [...], "first": ..., "extra": ...}`. `rules` may contain `skip_normal_care` and `skip_divine_care`; `first` is `"ufo"` or `"visit_page"`; `extra` is `"water"`, `"carrot"` or `"ufo"`. Only `group` is required. A test checks that every `first` and `extra` value is known.

## Testing and CI

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

The tests need neither a browser nor an account. They use small fake page objects, and the fake pages follow real HTML copied from the game. They cover the decision logic (every branch, plus an exhaustive check of the stable rules), the page readers, popup handling, the stable and spending rules, the training loop, the BLUP schedules (every task in every schedule must be known), the divine routines (the grid solver is checked for every possible reward position) and the command line.

GitHub Actions runs `ruff` and `pytest` on every push to `main` and on every pull request.

## Project structure

```
.
├── main.py                   # Command line entry point
├── login.py                  # Browser setup and login
├── config.example.json       # Example configuration (copy to config.json)
├── .env.example              # Example credentials (copy to .env)
├── requirements.txt          # Runtime dependencies
├── requirements-dev.txt      # Adds pytest and ruff
├── ruff.toml, pytest.ini
├── logs/                     # Log file and error screenshots (not committed)
├── .github/workflows/ci.yml  # ruff and pytest on every push and pull request
├── actions/
│   ├── horse_utils.py        # Reading a horse's age
│   ├── blup/                 # BLUP breeding automation and the breed schedules (data)
│   ├── care/                 # Daily care and stables
│   │   ├── care.py           # The care loop over the horses
│   │   ├── care_actions.py, care_utils.py, feeding.py # Care buttons, shared helpers, feeding
│   │   └── center.py         # Stables, paid places, spending limits
│   ├── divines/              # Everything for the divine horses
│   │   ├── divines_actions.py # The DIVINE_GROUPS registry and the actions of single horses
│   │   ├── divines_care.py, divines_functions.py # Nordic, Space and solar system care, shared helpers
│   │   ├── grid_solver.py    # Grid game solver (pure, no browser)
│   │   ├── grid_game.py      # Grid game on the page
│   │   └── dragon_battle.py, reindeer.py, wind.py, play.py, gem_actions.py
│   ├── competitions/         # Entering competitions, closing error popups
│   └── training/
│       ├── train_horses.py   # The training run
│       ├── horse_decision.py # HorseState and plan_horse (pure, no browser)
│       ├── state_readers.py  # Turns the page into a HorseState
│       ├── compete.py        # The competition action
│       ├── specialisation.py # Making a horse western, step by step
│       ├── specialisation_plan.py # Which step comes next (pure, no browser)
│       └── training.py       # Walks and skill training buttons
├── data/divines.json
├── utils/                    # Randomized delays, explicit-wait helpers, logging setup
└── tests/
```

## Known limitations and roadmap

- [x] Command line interface and a testable training flow
- [x] Unit tests and CI
- [x] Logging to the console and a rotating file, with a screenshot on failure
- [x] Click helpers that report failure instead of swallowing errors
- [ ] Config validation for the `blup` and `accounts` sections (the stable settings and the spending limits are validated)
- [ ] Stricter lint rules (for example no blind `except Exception`)
- The BLUP breeding step is done by hand: the bot waits for Enter
- Some divine routines (the agate and the pearl, the plants and the mushrooms, and the foal care round) are not done or not connected yet
- The newest divine routines are tested against fake pages that follow the real HTML, and have had less use in the live game
- Selectors depend on the game's HTML, so a change in the game can break the bot until the selectors are updated

## License

[MIT](LICENSE). See the disclaimer at the top: the license covers the code, not the game, which belongs to its operator.
