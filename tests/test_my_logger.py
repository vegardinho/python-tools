import logging
import os
import time
from pathlib import Path

import pytest

from python_tools.my_logger import (
    ColoredFormatter,
    MyLogger,
    TimestampedTimedRotatingFileHandler,
    default_logger,
)


def test_colored_formatter_colors_known_log_levels():
    formatter = ColoredFormatter("%(levelname)s %(message)s", "%Y")
    record = logging.LogRecord(
        "test", logging.INFO, __file__, 1, "hello", (), None
    )

    output = formatter.format(record)

    assert "\033[36mINFO\033[0m" in output
    assert "hello" in output


def test_logger_requires_a_handler_before_retrieval():
    logger = MyLogger(logger_name="test-no-handler")

    with pytest.raises(Exception, match="no handler"):
        logger.retrieve_logger()


def test_logger_can_write_to_a_file(tmp_path):
    logger = MyLogger(logger_name="test-file-logger")
    log_path = tmp_path / "test.log"
    logger.add_handler(level="INFO", filename=str(log_path), overwrite=True)

    logger.retrieve_logger().info("hello")
    for handler in logger.logger.handlers:
        handler.flush()

    assert "hello" in log_path.read_text(encoding="utf-8")


def test_log_directory_uses_level_names_for_default_filenames(tmp_path):
    logger = MyLogger(logger_name="test-level-filenames")

    logger.add_handler(level="DEBUG", write_to_file=True, log_dir=str(tmp_path))
    logger.add_handler(level="INFO", write_to_file=True, log_dir=str(tmp_path))

    filenames = {
        handler.baseFilename
        for handler in logger.logger.handlers
        if hasattr(handler, "baseFilename")
    }
    assert str(tmp_path / "DEBUG.log") in filenames
    assert str(tmp_path / "INFO.log") in filenames
    assert not (tmp_path / "10.log").exists()
    assert not (tmp_path / "20.log").exists()


def test_add_handler_preserves_positional_log_directory_argument(tmp_path):
    logger_obj = MyLogger(logger_name=f"test-positional-log-dir-{tmp_path.name}")
    logger_obj.add_handler(
        "INFO", None, True, False, 7, "D", 2, str(tmp_path)
    )
    handler = logger_obj.logger.handlers[0]

    try:
        logger_obj.retrieve_logger().info("hello")
        handler.flush()

        assert (tmp_path / "INFO.log").read_text(encoding="utf-8").count("hello") == 1
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_default_logger_uses_logs_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    logger = logging.getLogger("python_tools.my_logger")
    handlers = list(logger.handlers)
    for handler in handlers:
        logger.removeHandler(handler)
        handler.close()

    try:
        default_logger(log_dir=str(tmp_path / "logs"))
        filenames = {
            handler.baseFilename
            for handler in logger.handlers
            if hasattr(handler, "baseFilename")
        }
        assert str(tmp_path / "logs" / "DEBUG.log") in filenames
        assert str(tmp_path / "logs" / "INFO.log") in filenames
    finally:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()


def test_timestamped_handler_changes_filename_on_first_emit(tmp_path):
    log_path = tmp_path / "test.log"
    handler = TimestampedTimedRotatingFileHandler(str(log_path))
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None)

    handler.emit(record)

    assert handler.baseFilename != str(log_path)
    handler.close()


def test_seven_day_daily_interval_waits_seven_full_days(tmp_path, monkeypatch):
    log_path = tmp_path / "seven-day.log"
    initial_time = time.mktime((2025, 1, 7, 12, 0, 0, 0, 0, -1))
    current_time = [initial_time]
    log_path.touch()
    os.utime(log_path, (initial_time, initial_time))
    monkeypatch.setattr("logging.handlers.time.time", lambda: current_time[0])
    logger_obj = MyLogger(logger_name=f"test-seven-day-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        rollover_interval=7,
        rollover_type="D",
        max_log_megabytes=1,
    )
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()

    try:
        logger.info("before-week-boundary")
        handler.flush()

        current_time[0] = initial_time + 6 * 24 * 60 * 60
        logger.info("after-six-days")
        handler.flush()
        assert list(tmp_path.glob("seven-day.log.*")) == []

        current_time[0] = initial_time + 7 * 24 * 60 * 60
        logger.info("after-seven-days")
        handler.flush()

        backups = list(tmp_path.glob("seven-day.log.*"))
        assert len(backups) == 1
        assert "before-week-boundary" in backups[0].read_text(encoding="utf-8")
        assert "after-six-days" in backups[0].read_text(encoding="utf-8")
        assert "after-seven-days" in log_path.read_text(encoding="utf-8")
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_size_and_time_rotation_share_the_backup_limit(tmp_path, monkeypatch):
    log_path = tmp_path / "size.log"
    initial_time = time.mktime((2025, 1, 7, 12, 0, 0, 0, 0, -1))
    current_time = [initial_time]
    log_path.touch()
    os.utime(log_path, (initial_time, initial_time))
    monkeypatch.setattr("logging.handlers.time.time", lambda: current_time[0])
    logger_obj = MyLogger(logger_name=f"test-size-rotation-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        rollover_interval=1,
        rollover_type="D",
        max_log_megabytes=0.001,
        max_log_files=2,
    )
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()

    try:
        for index in range(7):
            logger.info("event-%d %s", index, "x" * 600)
            handler.flush()

        current_time[0] = initial_time + 24 * 60 * 60
        logger.info("event-7 %s", "x" * 600)
        handler.flush()

        backups = list(tmp_path.glob("size.log.*"))
        retained_logs = [path.read_text(encoding="utf-8") for path in backups]
        retained_logs.append(log_path.read_text(encoding="utf-8"))
        retained_content = "\n".join(retained_logs)
        time_backups = [path for path in backups if ".size-" not in path.name]

        assert len(backups) == 2
        assert len(time_backups) == 1
        assert "event-5" in retained_content
        assert "event-6" in retained_content
        assert "event-7" in retained_content
        assert "event-0" not in retained_content
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_size_rotation_is_disabled_when_no_limit_is_configured(tmp_path):
    log_path = tmp_path / "unlimited.log"
    logger_obj = MyLogger(logger_name=f"test-unlimited-size-{tmp_path.name}")
    logger_obj.add_handler(level="INFO", filename=str(log_path))
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()

    try:
        for index in range(3):
            logger.info("event-%d %s", index, "x" * 600)
        handler.flush()

        contents = log_path.read_text(encoding="utf-8")
        assert log_path.stat().st_size > 1_000
        assert list(tmp_path.glob("unlimited.log.*")) == []
        assert "event-0" in contents
        assert "event-2" in contents
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_timestamped_size_rotation_preserves_the_active_filename(tmp_path):
    log_path = tmp_path / "timestamped.log"
    log_path.touch()
    stale_time = time.time() - 2 * 24 * 60 * 60
    os.utime(log_path, (stale_time, stale_time))
    logger_obj = MyLogger(logger_name=f"test-timestamped-size-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        rollover_interval=1,
        max_log_megabytes=0.001,
        max_log_files=1,
        timestamp=True,
    )
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()

    try:
        logger.info("first-record %s", "x" * 600)
        handler.flush()
        active_path = handler.baseFilename
        assert list(tmp_path.glob(f"{Path(active_path).name}.*")) == []

        logger.info("second-record %s", "y" * 600)
        handler.flush()

        backups = list(tmp_path.glob(f"{Path(active_path).name}.size-*"))
        active_content = Path(active_path).read_text(encoding="utf-8")

        assert len(backups) == 1
        assert "first-record" in backups[0].read_text(encoding="utf-8")
        assert "second-record" in active_content
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()
