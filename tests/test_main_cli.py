# Target: tests/test_main_cli.py
"""Tests for the command line interface and task selection in main.py."""

import json

import pytest

import main


@pytest.fixture(autouse=True)
def no_log_files_or_screenshots(monkeypatch):
    """Keep these tests from creating logs/ in the working directory."""
    monkeypatch.setattr(main, "setup_logging", lambda *args, **kwargs: None, raising=False)
    monkeypatch.setattr(main, "save_screenshot", lambda *args, **kwargs: None, raising=False)


def write_config(tmp_path, config):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return str(path)


def record_tasks(monkeypatch, calls):
    """Replace every task with a recorder so that no browser work is done."""
    for name in main.TASKS:
        monkeypatch.setitem(main.TASKS, name, lambda driver, config, name=name: calls.append(name))


# --- load_config


def test_load_config_reads_a_json_file(tmp_path):
    path = write_config(tmp_path, {"blup": {"enabled": True}})
    assert main.load_config(path) == {"blup": {"enabled": True}}


def test_load_config_explains_a_missing_file(tmp_path):
    with pytest.raises(SystemExit) as error:
        main.load_config(str(tmp_path / "missing.json"))
    assert "config.example.json" in str(error.value)


def test_load_config_explains_invalid_json(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main.load_config(str(path))
    assert "Invalid JSON" in str(error.value)


# --- is_enabled


@pytest.mark.parametrize(
    "config, task, expected",
    [
        ({"accounts": [{"name": "a"}]}, "care", True),
        ({"accounts": []}, "care", False),
        ({}, "care", False),
        ({"blup": {"enabled": True}}, "blup", True),
        ({"blup": {"enabled": False}}, "blup", False),
        ({"blup": {}}, "blup", False),
        ({"training": {"enabled": True}}, "training", True),
        ({}, "training", False),
    ],
)
def test_is_enabled(config, task, expected):
    assert main.is_enabled(config, task) is expected


# --- command line arguments


def test_default_arguments():
    args = main.parse_args([])
    assert args.task is None
    assert args.config == "config.json"


def test_tasks_and_config_can_be_given():
    args = main.parse_args(["--task", "care", "blup", "--config", "other.json"])
    assert args.task == ["care", "blup"]
    assert args.config == "other.json"


def test_an_unknown_task_is_rejected():
    with pytest.raises(SystemExit) as error:
        main.parse_args(["--task", "dancing"])
    assert error.value.code == 2


# --- running the tasks


def test_nothing_runs_and_nobody_logs_in_when_no_task_is_enabled(tmp_path, monkeypatch):
    def no_login():
        raise AssertionError("must not log in without tasks")

    monkeypatch.setattr(main, "log_in", no_login)
    config = write_config(tmp_path, {"blup": {"enabled": False}})

    assert main.main(["--config", config]) == 0


def test_enabled_tasks_run_when_no_task_is_given(tmp_path, monkeypatch, make_driver):
    calls = []
    record_tasks(monkeypatch, calls)
    monkeypatch.setattr(main, "log_in", make_driver)
    config = write_config(
        tmp_path,
        {
            "blup": {"enabled": True},
            "training": {"enabled": False},
            "accounts": [{"name": "a", "horses": []}],
        },
    )

    assert main.main(["--config", config]) == 0
    assert calls == [task for task in main.TASKS if task in ("blup", "care")]


def test_tasks_always_run_in_the_fixed_order(tmp_path, monkeypatch, make_driver):
    calls = []
    record_tasks(monkeypatch, calls)
    monkeypatch.setattr(main, "log_in", make_driver)
    config = write_config(tmp_path, {})

    order = list(main.TASKS)
    main.main(["--task", *reversed(order), "--config", config])

    assert calls == order


def test_the_browser_is_closed_when_a_task_fails(tmp_path, monkeypatch, make_driver):
    calls = []
    record_tasks(monkeypatch, calls)
    first, second = list(main.TASKS)[:2]

    def failing_task(driver, config):
        raise RuntimeError("boom")

    monkeypatch.setitem(main.TASKS, first, failing_task)
    driver = make_driver()
    monkeypatch.setattr(main, "log_in", lambda: driver)
    config = write_config(tmp_path, {})

    with pytest.raises(RuntimeError):
        main.main(["--task", first, second, "--config", config])

    assert driver.quits == 1
    assert calls == []  # the tasks after the failing one did not run


def test_the_browser_is_closed_after_a_successful_run(tmp_path, monkeypatch, make_driver):
    record_tasks(monkeypatch, [])
    driver = make_driver()
    monkeypatch.setattr(main, "log_in", lambda: driver)
    config = write_config(tmp_path, {})

    main.main(["--task", "care", "--config", config])

    assert driver.quits == 1


# --- logging


def test_verbose_is_off_by_default_and_can_be_switched_on():
    assert main.parse_args([]).verbose is False
    assert main.parse_args(["-v"]).verbose is True
    assert main.parse_args(["--verbose"]).verbose is True


def test_logging_is_set_up_with_the_verbose_option(tmp_path, monkeypatch, make_driver):
    calls = []
    monkeypatch.setattr(main, "setup_logging", lambda verbose=False, **kwargs: calls.append(verbose))
    record_tasks(monkeypatch, [])
    monkeypatch.setattr(main, "log_in", make_driver)
    config = write_config(tmp_path, {})

    main.main(["--task", "care", "--config", config])
    main.main(["--task", "care", "-v", "--config", config])

    assert calls == [False, True]


def test_a_failed_run_is_logged_with_its_traceback_and_leaves_a_screenshot(
    tmp_path, monkeypatch, make_driver, caplog
):
    first = list(main.TASKS)[0]

    def failing_task(driver, config):
        raise RuntimeError("boom")

    monkeypatch.setitem(main.TASKS, first, failing_task)
    driver = make_driver()
    monkeypatch.setattr(main, "log_in", lambda: driver)
    taken = []
    monkeypatch.setattr(main, "save_screenshot", lambda d: taken.append(d))
    config = write_config(tmp_path, {})

    with pytest.raises(RuntimeError):
        main.main(["--task", first, "--config", config])

    assert taken == [driver]
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert len(errors) == 1
    assert errors[0].exc_info is not None  # the traceback is in the log