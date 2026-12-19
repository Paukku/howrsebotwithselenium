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
- **Divines:** each divine's own tasks and rewards, plus group-specific care routines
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
- a paid booking is checked afterwards, and the settings are validated before the browser does anything
- the total spent is printed at the end of every run, also after an error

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
python main.py --task blup care      # run only the given tasks (blup, care, training)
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
      "feeding": "automated",
      "fallback_stable": {"owner": "Another Owner", "days": 30,   "max_price": 600, "budget": 5000},
      "horses": [{"id": 12345678, "amount": 1, "skip_feeding": false}]
    }
  ],
  "blup": {
    "enabled": true,
    "horse_id": 12345678,
    "amount": 1,
    "feeding": "automated",
    "own_stable_owner": "your_stable_owner",
  },
  "training": {
    "enabled": true,
    "horse_id": 12345678,
    "amount": 1,
    "feeding": "automated",
    "done_stable": {"owner": "StableOwner", "days": 3, "max_price": 60, "budget": 120}
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `accounts[].name` | string | yes | Label shown in the output. Login uses the credentials in `.env` |
| `accounts[].feeding` | string | no | Feeding mode, for example `"automated"` |
| `accounts[].horses[].id` | int | yes | Horse ID |
| `accounts[].horses[].amount` | int | yes | Number of horses |
| `accounts[].horses[].skip_feeding` | bool | no | Skip feeding this horse |
| `blup.enabled`, `training.enabled` | bool | yes | Run this section when no `--task` is given |
| `blup.horse_id`, `training.horse_id` | int | yes | The horse the run starts from |
| `blup.amount`, `training.amount` | int | yes | How many BLUP rounds, or how many horses to train |
| `blup.feeding`, `training.feeding` | string | no | Feeding mode, for example `"automated"` |
| `blup.own_stable_owner` | string | yes | Owner of the reserved stable used by the BLUP task `metsätalli` (a free place, booked for 60 days) |
| `training.done_stable.owner` | string | yes | Owner of the reserved stable for fully trained horses, exactly as in the reserved list |
| `training.done_stable.days` | int | yes | How long to book: 3, 10, 30 or 60 days |
| `training.done_stable.max_price` | int | yes | Most to pay for one place, in equus. `0` means free places only |
| `training.done_stable.budget` | int | no | Most to spend in one run, in equus. Without it only `max_price` applies |

## Testing and CI

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

The tests need neither a browser nor an account. They use small fake page objects, and the fake pages follow real HTML copied from the game. They cover the decision logic (every branch, plus an exhaustive check of the stable rules), the page readers, popup handling, the stable and spending rules, the training loop, the BLUP schedules (every task in every schedule must be known) and the command line.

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
│   ├── care/                 # Daily care, stables, divines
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
- [ ] Config validation for the `blup` and `accounts` sections (only `training.done_stable` is validated)
- [ ] Stricter lint rules (for example no blind `except Exception`)
- The BLUP breeding step is done by hand: the bot waits for Enter
- Selectors depend on the game's HTML, so a change in the game can break the bot until the selectors are updated
