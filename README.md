# Python Tools <!-- omit in toc -->

A collection of custom handy tools for python.

The reusable modules are provided under the `python_tools` package namespace:

```python
from python_tools.email_errors import email_errors
from python_tools.my_logger import MyLogger
from python_tools.notify import PasswordNotExists
```

The supported public modules and symbols are explicitly listed in each
module's `__all__`. The SMTP transport is internal (`python_tools._send_email`)
and should be accessed through `python_tools.notify.mail`.

## Email password

`notify.mail` and `email_errors` only use the password passed as `password`.
Keep it in the calling project's `.env` file (ignored by git), load it there,
and pass it on:

```python
email_errors(error, "me@example.com", password=os.environ["EMAIL_PASSWORD"])
```

`python_tools` does not read `.env` itself, and there is no Keychain or
password-file lookup. Without a password, `mail` raises `PasswordNotExists`.

## Error history

`email_errors` keeps every failed run and every email it sent in
`history_file`, and uses the sent emails to space out the next ones. A failed
run is always recorded, but an email is only recorded once it has been sent:

| Failed run | Error recorded | Email recorded | Exit |
| --- | --- | --- | --- |
| Email sent | yes | yes | returns to the caller |
| Next email not due yet | yes | no | returns to the caller |
| No internet | yes | no | code 0 |
| Online, but sending failed | yes | no | code 1 |

An email that could not be sent does not delay the next one: the next failed
run tries again if an email is due. Calling `email_errors` with `None` after a
successful run clears the history.

## Testing

The tests are in `tests/` and use `pytest`. This project uses
[uv](https://docs.astral.sh/uv/) for dependency and environment management.
Set up the environment and run the tests with:

```sh
uv sync
uv run pytest -q
```

The suite tests:

- file creation and age/pattern-based file removal
- logger formatting, handler setup, file output, and timestamped rotation
- SMTP message creation, HTML content, attachments, and missing files
- Pushover credential validation and HTTP requests
- email password requirement and delegation
- error-history reset and throttled failure recording
- error history when offline or when sending fails
- basic scraper URL validation

Scraper tests are skipped when the optional scraper dependencies are not
installed. Enable them with:

```sh
uv sync --extra scraper
uv run pytest -q
```

## Contents

- [My Logger (my_logger.py)](#my-logger-my_loggerpy)
  - [Levels](#levels)
  - [Setup](#setup)
  - [Example](#example)

## My Logger \(my_logger.py\)

Wrapper for `logging` package in Python. Key features:

- Colored formatting.
- Automatic deletion of old logs.
- Predefined levels with corresponding color.
- Add any number of handlers, including simulatneous stdout and file write.

### Levels

`'DEBUG'   : 37, # grey`</br>
`'INFO'    : 36, # cyan`</br>
`'WARNING' : 33, # yellow`</br>
`'ERROR'   : 31, # red`</br>
`'CRITICAL': 41, # white, red fill`</br>

### Setup

Initialize object, add handlers and retrieve logger.

### Methods

```python
add_handler(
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
)
```
- set_logger_level(new_level)
- retrieve_logger()

File handlers rotate at their configured time interval. For example,
`rollover_interval=7` with `rollover_type="D"` means seven days, not seven
weeks. Set `max_log_megabytes` to also rotate an active file when it reaches
that size; the first of the time or size limits triggers rotation.
`max_log_files` is the number of rotated backups retained in addition to the
active file. Size rotation is disabled when `max_log_megabytes` is omitted.

### Example

The example below adds four handlers, of which one logs to stdout, and the rest to specific files.

`log_obj = MyLogger()`</br>
`log_obj.add_handler(level="INFO")`</br>
`log_obj.add_handler(level="WARNING", filename="logs/err.log")`</br>
`log_obj.add_handler(level="INFO", filename="logs/info.log")`</br>
`log_obj.add_handler(level="DEBUG", filename="logs/all.log")`</br>
`logger = log_obj.retrieve_logger()`
