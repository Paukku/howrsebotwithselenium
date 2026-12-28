# Target: tests/test_logging_setup.py
"""Tests for the logging setup and the error screenshot (utils/logging_setup.py)."""

import logging

import pytest
from selenium.common.exceptions import WebDriverException

from utils import logging_setup

log = logging.getLogger("howrsebot.test")


@pytest.fixture(autouse=True)
def clean_root_logger():
  """Remove the handlers this module adds, and restore the root level afterwards."""
  root = logging.getLogger()
  level = root.level
  yield
  for handler in [h for h in root.handlers if getattr(h, "howrsebot", False)]:
    root.removeHandler(handler)
    handler.close()
  root.setLevel(level)


def read_log_file(log_dir):
  for handler in logging.getLogger().handlers:
    handler.flush()
  return (log_dir / logging_setup.LOG_FILE).read_text(encoding="utf-8")


def test_the_log_folder_and_file_are_created(tmp_path):
  log_dir = tmp_path / "nested" / "logs"

  logging_setup.setup_logging(log_dir=log_dir)
  log.info("hello")

  assert "hello" in read_log_file(log_dir)


def test_the_console_shows_info_and_the_file_also_keeps_debug(tmp_path, capsys):
  logging_setup.setup_logging(log_dir=tmp_path)

  log.debug("detail")
  log.info("progress")

  console = capsys.readouterr().err
  assert "progress" in console
  assert "detail" not in console
  file_text = read_log_file(tmp_path)
  assert "progress" in file_text and "detail" in file_text


def test_verbose_shows_debug_on_the_console_too(tmp_path, capsys):
  logging_setup.setup_logging(verbose=True, log_dir=tmp_path)

  log.debug("detail")

  assert "detail" in capsys.readouterr().err


def test_the_file_line_has_the_level_and_the_logger_name(tmp_path):
  logging_setup.setup_logging(log_dir=tmp_path)

  log.warning("watch out")

  line = read_log_file(tmp_path).strip().splitlines()[-1]
  assert "WARNING" in line and "howrsebot.test" in line and "watch out" in line


def test_setting_up_twice_does_not_repeat_every_line(tmp_path):
  logging_setup.setup_logging(log_dir=tmp_path)
  logging_setup.setup_logging(log_dir=tmp_path)

  log.info("only once")

  assert read_log_file(tmp_path).count("only once") == 1


def test_talkative_libraries_are_kept_quiet(tmp_path):
  logging_setup.setup_logging(verbose=True, log_dir=tmp_path)

  assert logging.getLogger("selenium").level == logging.WARNING
  assert logging.getLogger("urllib3").level == logging.WARNING


# --- screenshots


def test_a_screenshot_is_saved_into_the_log_folder(tmp_path, make_driver):
  driver = make_driver()

  path = logging_setup.save_screenshot(driver, log_dir=tmp_path)

  assert path.parent == tmp_path
  assert path.name.startswith("error_") and path.suffix == ".png"
  assert driver.screenshots == [str(path)]


def test_a_screenshot_that_fails_is_a_warning_and_not_a_second_error(tmp_path, make_driver, caplog):
  driver = make_driver()

  def broken(path):
    raise WebDriverException("the browser is gone")

  driver.save_screenshot = broken

  assert logging_setup.save_screenshot(driver, log_dir=tmp_path) is None
  assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_the_path_of_the_screenshot_is_logged(tmp_path, make_driver, caplog):
  caplog.set_level(logging.INFO)

  path = logging_setup.save_screenshot(make_driver(), log_dir=tmp_path)

  assert str(path) in caplog.text
