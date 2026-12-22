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

        assert len(backups) == 2
        assert all(path.name.startswith("size.log.2025-01-07") for path in backups)
        assert "event-5" in retained_content
        assert "event-6" in retained_content
        assert "event-7" in retained_content
        assert "event-0" not in retained_content
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_size_rotation_uses_date_names_with_suffixes_for_collisions(
    tmp_path, monkeypatch
):
    log_path = tmp_path / "date-named.log"
    initial_time = time.mktime((2025, 1, 7, 12, 0, 0, 0, 0, -1))
    monkeypatch.setattr("logging.handlers.time.time", lambda: initial_time)
    logger_obj = MyLogger(logger_name=f"test-date-named-rotation-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        max_log_megabytes=0.001,
        max_log_files=3,
    )
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()

    try:
        for index in range(3):
            logger.info("event-%d %s", index, "x" * 600)
            handler.flush()

        backups = sorted(path.name for path in tmp_path.glob("date-named.log.*"))

        assert backups == [
            "date-named.log.2025-01-07",
            "date-named.log.2025-01-07.1",
        ]
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_startup_migrates_retained_legacy_backups_and_prunes_oldest(tmp_path):
    log_path = tmp_path / "startup.log"
    log_path.touch()
    oldest_backup = tmp_path / "startup.log.2025-01-01"
    oldest_backup.write_text("oldest", encoding="utf-8")
    oldest_time = time.mktime((2025, 1, 10, 12, 0, 0, 0, 0, -1))
    os.utime(oldest_backup, (oldest_time, oldest_time))
    first_legacy_timestamp = time.mktime((2025, 1, 7, 12, 0, 0, 0, 0, -1))
    second_legacy_timestamp = first_legacy_timestamp + 60
    first_legacy = tmp_path / f"startup.log.size-{int(first_legacy_timestamp * 1e9)}"
    second_legacy = tmp_path / f"startup.log.size-{int(second_legacy_timestamp * 1e9)}"
    first_legacy.write_text("first legacy", encoding="utf-8")
    second_legacy.write_text("second legacy", encoding="utf-8")
    first_legacy_mtime = time.mktime((2025, 1, 2, 12, 0, 0, 0, 0, -1))
    second_legacy_mtime = time.mktime((2025, 1, 3, 12, 0, 0, 0, 0, -1))
    os.utime(first_legacy, (first_legacy_mtime, first_legacy_mtime))
    os.utime(second_legacy, (second_legacy_mtime, second_legacy_mtime))
    other_handler_backup = tmp_path / "other.log.size-123"
    other_handler_backup.write_text("other handler", encoding="utf-8")
    unrelated_file = tmp_path / "startup.log.notes"
    unrelated_file.write_text("unrelated", encoding="utf-8")

    logger_obj = MyLogger(logger_name=f"test-startup-retention-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        max_log_megabytes=1,
        max_log_files=2,
    )
    handler = logger_obj.logger.handlers[0]

    try:
        backups = sorted(path.name for path in tmp_path.glob("startup.log.2025-*"))

        assert not oldest_backup.exists()
        assert backups == [
            "startup.log.2025-01-07",
            "startup.log.2025-01-07.1",
        ]
        assert (tmp_path / backups[0]).read_text(encoding="utf-8") == "first legacy"
        assert (tmp_path / backups[1]).read_text(encoding="utf-8") == "second legacy"
        assert not first_legacy.exists()
        assert not second_legacy.exists()
        assert other_handler_backup.read_text(encoding="utf-8") == "other handler"
        assert unrelated_file.read_text(encoding="utf-8") == "unrelated"
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_startup_prunes_date_backups_without_a_size_limit(tmp_path):
    log_path = tmp_path / "timed-only.log"
    log_path.touch()
    backups = [
        tmp_path / f"timed-only.log.2025-01-0{day}"
        for day in range(1, 4)
    ]
    for day, backup in enumerate(backups, start=1):
        backup.write_text(f"day {day}", encoding="utf-8")
        timestamp = time.mktime((2025, 1, 4 - day, 12, 0, 0, 0, 0, -1))
        os.utime(backup, (timestamp, timestamp))

    logger_obj = MyLogger(logger_name=f"test-timed-startup-retention-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        max_log_files=1,
    )
    handler = logger_obj.logger.handlers[0]

    try:
        retained_backups = list(tmp_path.glob("timed-only.log.2025-*"))

        assert retained_backups == [backups[-1]]
        assert retained_backups[0].read_text(encoding="utf-8") == "day 3"
        assert log_path.exists()
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()


def test_oversized_record_is_preserved_in_rotated_backup(tmp_path):
    log_path = tmp_path / "oversized.log"
    logger_obj = MyLogger(logger_name=f"test-oversized-record-{tmp_path.name}")
    logger_obj.add_handler(
        level="INFO",
        filename=str(log_path),
        max_log_megabytes=0.001,
        max_log_files=1,
    )
    handler = logger_obj.logger.handlers[0]
    logger = logger_obj.retrieve_logger()
    oversized_message = "x" * 3000

    try:
        logger.info(oversized_message)
        handler.flush()
        logger.info("next record")
        handler.flush()

        backups = list(tmp_path.glob("oversized.log.*"))

        assert len(backups) == 1
        assert oversized_message in backups[0].read_text(encoding="utf-8")
        assert "next record" in log_path.read_text(encoding="utf-8")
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

        backups = list(tmp_path.glob(f"{Path(active_path).name}.*"))
        active_content = Path(active_path).read_text(encoding="utf-8")

        assert len(backups) == 1
        assert ".size-" not in backups[0].name
        assert "first-record" in backups[0].read_text(encoding="utf-8")
        assert "second-record" in active_content
    finally:
        logger_obj.logger.removeHandler(handler)
        handler.close()
