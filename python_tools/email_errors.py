import json
import arrow
from python_tools import notify
import os
import socket
from python_tools.my_logger import default_logger

from python_tools.i_o_utilities import create_files

# First direct error email, then error summary at the end of the day
# Then error summary on day 3, then day 7 etc.

SEND_INTERVALS = [0, 1, 2, 4, 7, 15]
NOW = arrow.now()

__all__ = ["email_errors", "NoInternetError"]

class NoInternetError(OSError):
    """Raised when there is no internet connection."""
    pass

def email_errors(
    exception,
    email,
    script="[ukjent]",
    history_file="error_email.json",
    logger=None,
    log_file=None,
    pwd_file=None,
    keychain_name=None,
    password=None,
):
    log_file_path = []
    if log_file:
        abs_log_file = os.path.abspath(log_file)
        if os.path.exists(abs_log_file):
            log_file_path = [abs_log_file]
    log = logger or default_logger(log_dir=".")

    create_files(history_file)

    with open(history_file, "r+") as fp:
        try:
            fp_content = fp.read()
            fp.seek(0)

            days_since_send = 0

            if fp_content == "":
                log.info("History file is empty; initializing error and email history.")
                dates = {"error": [], "error_sent": []}
                log.debug(dates)
            else:
                log.info("Reading existing error and email history.")
                dates = json.loads(fp_content)
                if dates["error_sent"]:
                    last_send_date = arrow.get(dates["error_sent"][-1])
                    days_since_send = (NOW - last_send_date).days

            if exception is None:
                log.info("No exception provided, resetting error log.")
                dates = {"error": [], "error_sent": []}
            else:
                log.info("Exception provided, logging error and checking if email should be sent.")
                dates["error"].append(NOW.format())

                next_send_limit = SEND_INTERVALS[
                    -1
                ]  # Fallback interval is last element in list.
                num_sent = len(dates["error_sent"])
                if num_sent < len(SEND_INTERVALS):
                    next_send_limit = SEND_INTERVALS[num_sent]

                if not has_internet():
                    raise NoInternetError(
                        "No internet connection."
                    )

                # Send mail if more time passed than corresponding interval
                log.debug(f"last: {days_since_send}, next: {next_send_limit}")
                if days_since_send >= next_send_limit:
                    log.info("Day limit exceeded. Attempting to send email")
                    try:
                        body = (
                            f"Det oppstod en feil under kjøring av skriptet '{script}'.\n\n"
                            f"Antall feilkjøringer siden nullstilling: {len(dates['error'])}.\n\n"
                            f"Feilmelding: {exception}"
                        )
                        mail_kwargs = {
                            "sender_email": email,
                            "files": log_file_path,
                        }
                        if pwd_file is not None:
                            mail_kwargs["pwd_file"] = pwd_file
                        if keychain_name is not None:
                            mail_kwargs["keychain_name"] = keychain_name
                        if password is not None:
                            mail_kwargs["password"] = password
                        notify.mail(
                            email,
                            "Feil under kjøring av skript",
                            body,
                            **mail_kwargs,
                        )
                        log.info("Email sent. Appending to list.")
                        dates["error_sent"].append(NOW.format())
                    except Exception as e:
                        # Exit before marking as send if error on send. Make sure fp is not corrupted.
                        log.error(f"Could not send email. Error:{e}")
                        fp.close()
                        exit(1)
                else:
                    log.warning("Limit not exceed for new error email. Skipping send.")
                    days_until_next_send = next_send_limit - days_since_send
                    log.warning(
                        f"Next error email will be sent in {days_until_next_send} day(s)."
                    )

            fp.seek(0)
            fp.truncate()  # Truncate the file to remove any leftover data
            log.info("Dumping updated dates to json")
            json.dump(dates, fp)
        except (FileNotFoundError, PermissionError, IsADirectoryError, OSError) as e:
            log.error(f"Could not read or process the file. Error: {e}")
            fp.seek(0)
            fp.truncate()  # Clear the file contents
            raise IOError("Could not read or process the file.") from e
        except NoInternetError as e:
            log.error(f"Could not send email due to no internet connection. Exiting with code 0 to avoid cronjob send. Error: {e}")
            exit(0)


def has_internet(host="1.1.1.1", port=53, timeout=2):
    """
    Checks internet connectivity by attempting to connect to a public DNS server (Cloudflare).
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return True
    except socket.error:
        return False

if __name__ == "__main__":
    # Test use case
    email_errors(
        None,
        "landsverk.vegard@gmail.com",
        history_file="./data/error_email.json",
        log_file="./send.history",
    )
    # notify.mail('landsverk.vegard@gmail.com', 'Test', 'Vi sender files',
    #             files=['/Users/vegardlandsverk/Downloads/unnamed.png'])
