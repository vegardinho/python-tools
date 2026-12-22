import logging
import os
import re
import sys
import time
from copy import copy
from datetime import datetime
from logging import Formatter
from logging.handlers import TimedRotatingFileHandler

from python_tools.i_o_utilities import create_files

__all__ = ["MyLogger", "default_logger"]


class _SizeAndTimedRotatingFileHandler(TimedRotatingFileHandler):
    """Rotate a file on its timed schedule or when it reaches a size limit."""

    SIZE_BACKUP_PATTERN = re.compile(r"size-(\d+)(?:-\d+)*")

    def __init__(
        self,
        filename,
        when="h",
        interval=1,
        backupCount=0,
        encoding=None,
        delay=False,
        utc=False,
        atTime=None,
        maxBytes=0,
    ):
        if maxBytes < 0:
            raise ValueError("maxBytes must be non-negative")
        self.maxBytes = maxBytes
        self._size_rollover = False
        super().__init__(
            filename, when, interval, backupCount, encoding, delay, utc, atTime
        )
        if not getattr(self, "_defer_startup_cleanup", False):
            self._enforce_backup_limit()

    def shouldRollover(self, record):
        self._size_rollover = False
        if super().shouldRollover(record):
            return True
        if self.maxBytes <= 0:
            return False
        if self.stream is None:
            self.stream = self._open()

        current_size = os.path.getsize(self.baseFilename)
        if current_size == 0:
            return False
        message = f"{self.format(record)}{self.terminator}"
        message_size = len(message.encode(self.stream.encoding or "utf-8"))
        if current_size + message_size >= self.maxBytes:
            self._size_rollover = True
            return True
        return False

    def rotation_filename(self, default_name):
        if not self._size_rollover:
            return super().rotation_filename(default_name)

        return self._unused_backup_name(self._formatted_time_suffix(time.time()))

    def rotate(self, source, dest):
        super().rotate(source, dest)
        if self.maxBytes > 0 and os.path.exists(dest):
            existing_backups = [
                path for path in self._list_backup_files() if path != dest
            ]
            newest_mtime = max(
                (os.stat(path).st_mtime_ns for path in existing_backups),
                default=0,
            )
            destination_stat = os.stat(dest)
            rotation_mtime = max(time.time_ns(), newest_mtime + 1)
            os.utime(
                dest,
                ns=(destination_stat.st_atime_ns, rotation_mtime),
            )

    def getFilesToDelete(self):
        backups = self._ordered_backup_files()
        excess_count = max(0, len(backups) - self.backupCount)
        return backups[:excess_count]

    def _list_backup_files(self):
        directory, basename = os.path.split(self.baseFilename)
        prefix = basename + "."
        backups = []
        for filename in os.listdir(directory):
            if not filename.startswith(prefix):
                continue
            suffix = filename[len(prefix) :]
            if (
                self._is_date_backup_suffix(suffix)
                or self.SIZE_BACKUP_PATTERN.fullmatch(suffix)
            ):
                backups.append(os.path.join(directory, filename))
        return backups

    def _is_date_backup_suffix(self, suffix):
        if self.extMatch.fullmatch(suffix):
            return True
        date_suffix, separator, collision_suffix = suffix.rpartition(".")
        return bool(
            separator
            and collision_suffix.isdigit()
            and self.extMatch.fullmatch(date_suffix)
        )

    def _backup_sort_key(self, path):
        basename = os.path.basename(path)
        suffix = basename[len(os.path.basename(self.baseFilename)) + 1 :]
        legacy_match = self.SIZE_BACKUP_PATTERN.fullmatch(suffix)
        if legacy_match:
            timestamp_ns = int(legacy_match.group(1))
            timestamp = timestamp_ns // 1_000_000_000
            return self._formatted_time_suffix(timestamp), timestamp_ns, path

        date_suffix = suffix
        if not self.extMatch.fullmatch(suffix):
            date_suffix = suffix.rpartition(".")[0]
        return date_suffix, os.stat(path).st_mtime_ns, path

    def _ordered_backup_files(self):
        backups = self._list_backup_files()
        backups.sort(key=self._backup_sort_key)
        return backups

    def _formatted_time_suffix(self, timestamp):
        time_tuple = time.gmtime(timestamp) if self.utc else time.localtime(timestamp)
        return time.strftime(self.suffix, time_tuple)

    def _unused_backup_name(self, date_suffix):
        candidate = f"{self.baseFilename}.{date_suffix}"
        collision = 0
        while os.path.lexists(candidate):
            collision += 1
            candidate = f"{self.baseFilename}.{date_suffix}.{collision}"
        return candidate

    def _enforce_backup_limit(self):
        directory = os.path.dirname(self.baseFilename)
        if not os.path.isdir(directory):
            return

        backups = self._ordered_backup_files()
        excess_count = max(0, len(backups) - self.backupCount)
        for path in backups[:excess_count]:
            os.remove(path)

        for path in backups[excess_count:]:
            basename = os.path.basename(path)
            suffix = basename[len(os.path.basename(self.baseFilename)) + 1 :]
            match = self.SIZE_BACKUP_PATTERN.fullmatch(suffix)
            if match:
                timestamp = int(match.group(1)) // 1_000_000_000
                date_suffix = self._formatted_time_suffix(timestamp)
                os.rename(path, self._unused_backup_name(date_suffix))

    def doRollover(self):
        try:
            super().doRollover()
        finally:
            self._size_rollover = False
        self._enforce_backup_limit()


class TimestampedTimedRotatingFileHandler(_SizeAndTimedRotatingFileHandler):
    """
    A custom TimedRotatingFileHandler that adds timestamps to the base filename
    when the file is first written to.
    """

    def __init__(
        self,
        filename,
        when="h",
        interval=1,
        backupCount=0,
        encoding=None,
        delay=False,
        utc=False,
        atTime=None,
        maxBytes=0,
    ):
        self._original_filename = filename
        self._timestamp_added = False
        self._defer_startup_cleanup = True
        super().__init__(
            filename,
            when,
            interval,
            backupCount,
            encoding,
            delay,
            utc,
            atTime,
            maxBytes,
        )

    def emit(self, record):
        """
        Add timestamp to filename on first write.
        """
        if not self._timestamp_added:
            self._add_timestamp_to_filename()
            self._timestamp_added = True
        super().emit(record)

    def _add_timestamp_to_filename(self):
        """
        Add timestamp to the base filename.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        base_name, ext = os.path.splitext(self._original_filename)
        new_filename = f"{base_name}_{timestamp}{ext}"

        if self.stream:
            self.stream.close()
        self.baseFilename = os.path.abspath(new_filename)
        if not self.delay:
            self.stream = self._open()
            rollover_time = os.stat(self.baseFilename).st_mtime
        else:
            rollover_time = time.time()
        self.rolloverAt = self.computeRollover(int(rollover_time))
        self._enforce_backup_limit()


class ColoredFormatter(Formatter):
    """
    A custom formatter to add colors to log levels for better readability in the console.
    """

    MAPPING = {
        "DEBUG": 37,  # grey
        "INFO": 36,  # cyan
        "WARNING": 33,  # yellow
        "ERROR": 31,  # red
        "CRITICAL": 41,  # white, red fill
    }

    PREFIX = "\033["
    SUFFIX = "\033[0m"

    def __init__(self, pattern, date_fmt):
        """
        Initialize the ColoredFormatter with a pattern and date format.

        :param pattern: The log message format pattern.
        :param date_fmt: The date format pattern.
        """
        Formatter.__init__(self, pattern, datefmt=date_fmt)

    def format(self, record):
        """
        Format the log record with colors based on the log level.

        :param record: The log record to format.
        :return: The formatted log record with colors.
        """
        colored_record = copy(record)
        levelname = colored_record.levelname
        seq = ColoredFormatter.MAPPING.get(levelname, 37)  # default white
        colored_levelname = ("{0}{1}m{2}{3}").format(
            ColoredFormatter.PREFIX, seq, levelname, ColoredFormatter.SUFFIX
        )
        colored_record.levelname = colored_levelname
        return Formatter.format(self, colored_record)


class MyLogger:
    """
    A custom logger class to handle logging with colored output and file rotation.
    """

    FORMAT = (
        "%(asctime)s %(filename)s [%(levelname)s] %(funcName)s:%(lineno)-6s %(message)s"
    )
    DATE_FMT = "%Y-%m-%d %H:%M:%S"
    FORMATTER = ColoredFormatter(FORMAT, DATE_FMT)

    def __init__(self, logger_base_level="DEBUG", logger_name=__name__):
        """
        Initialize the MyLogger instance.

        :param logger_base_level: Handlers only receive logs from this level upwards.
        :param logger_name: Name used for storing logger in internal logger hierarchy. Should be exclusive.
        """
        self.logger_level = getattr(logging, logger_base_level)
        self.logger = logging.getLogger(logger_name)
        self.logger.setLevel(self.logger_level)
        self.logger.propagate = False

    def add_handler(
        self,
        level=None,
        filename=None,
        write_to_file=False,
        overwrite=False,
        rollover_interval=7,
        rollover_type="D",
        max_log_files=7,
        log_dir=None,
        timestamp=False,
        max_log_megabytes=None,
    ):
        """
        Add a handler for logging to std.out or a rotating file.

        :param level: Logging level. Defaults to self.logger level.
        :param filename: If provided, add filehandler with filename, else add streamhandler.
        :param overwrite: Whether to overwrite log file on run.
        :param rollover_interval: Number of units between time-based rotations.
        :param rollover_type: Unit and schedule for time-based rotation; defaults to days.
        :param max_log_files: Number of rotated backup files to retain.
        :param max_log_megabytes: Optional active-file limit in units of 1024 ** 2 bytes.
        :param timestamp: Whether to add timestamp to filename when first written to.
        :return: MyLogger object.
        """
        if max_log_megabytes is not None and max_log_megabytes <= 0:
            raise ValueError("max_log_megabytes must be greater than zero")
        max_bytes = (
            max(1, int(max_log_megabytes * 1024 * 1024))
            if max_log_megabytes is not None
            else 0
        )
        if isinstance(level, str):
            level = getattr(logging, level)
        else:
            level = level if level is not None else self.logger_level
        if write_to_file or filename or log_dir:
            if log_dir:  # Remove trailing slash
                log_dir = log_dir[:-1] if log_dir[-1] == "/" else log_dir
            filename = (
                filename if filename else f"{log_dir}/{logging.getLevelName(level)}.log"
            )
            create_files(filename)
            if overwrite:
                handler = logging.FileHandler(mode="w", filename=filename)
            else:
                if timestamp:
                    handler = TimestampedTimedRotatingFileHandler(
                        filename,
                        when=rollover_type,
                        interval=rollover_interval,
                        backupCount=max_log_files,
                        maxBytes=max_bytes,
                    )
                elif max_bytes > 0:
                    handler = _SizeAndTimedRotatingFileHandler(
                        filename,
                        when=rollover_type,
                        interval=rollover_interval,
                        backupCount=max_log_files,
                        maxBytes=max_bytes,
                    )
                else:
                    handler = _SizeAndTimedRotatingFileHandler(
                        filename,
                        when=rollover_type,
                        interval=rollover_interval,
                        backupCount=max_log_files,
                        maxBytes=max_bytes,
                    )
        else:
            handler = logging.StreamHandler(sys.stdout)

        handler.setFormatter(MyLogger.FORMATTER)
        handler.setLevel(level)

        # Only add handler if it is not already added
        existing_filenames = {
            h.baseFilename
            for h in self.logger.handlers
            if hasattr(h, "baseFilename")
        }
        if not hasattr(handler, "baseFilename") or handler.baseFilename not in existing_filenames:
            self.logger.addHandler(handler)
        else:
            print(f"Handler with filename {handler.baseFilename} already added.")
        return self

    def set_logger_level(self, new_level):
        """
        Set the logging level on the logger.

        :param new_level: The new logging level to set.
        """
        self.logger_level = getattr(logging, new_level)
        self.logger.setLevel(self.logger_level)
        return

    def retrieve_logger(self):
        """
        Retrieve the logger instance. Raises an exception if no handlers are added.

        :return: The logger instance.
        """
        if not self.logger.hasHandlers():
            raise Exception(
                "Logger has no handler, and will not produce any logs. Please add at least one handler."
            )
        return self.logger


def default_logger(log_dir=".", timestamp=False):
    """
    Configure logging for the application.

    :param log_dir: Directory for log files.
    :param timestamp: Whether to add timestamps to log filenames.
    :return: Configured logger instance.
    """
    logger = (
        MyLogger()
        .add_handler(level="INFO")
        .add_handler(
            level="DEBUG", write_to_file=True, log_dir=log_dir, timestamp=timestamp
        )
        .add_handler(
            level="INFO", write_to_file=True, log_dir=log_dir, timestamp=timestamp
        )
        .retrieve_logger()
    )
    return logger


# Test use case:
if __name__ == "__main__":
    log = default_logger()

    log.debug("hei")
    log.info("hei")
    log.warning("hei")
    log.error("hei")
    log.critical("hei")
