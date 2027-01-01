import os
import http.client
import urllib
from python_tools import _send_email
from python_tools.my_logger import default_logger
import yaml
import logging

logger = logging.getLogger(__name__)

__all__ = [
    "mail",
    "push_notification",
    "PushoverKeysNotFound",
    "PushoverNotificationFailed",
    "PasswordNotExists",
]


class PushoverKeysNotFound(Exception):
    pass


class PushoverNotificationFailed(Exception):
    pass

class PasswordNotExists(Exception):
    pass


def push_notification(
    text, pushover_token=None, pushover_key=None, secrets_file="./input/secrets.yaml"
):
    logger.info("Starting push_notification function")
    secrets_file = os.path.abspath(secrets_file)  # Resolve the absolute path
    logger.debug(f"Resolved secrets file path: {secrets_file}")

    if os.path.exists(secrets_file):
        with open(secrets_file, "r") as f:
            secrets = yaml.safe_load(f)
            pushover_key = secrets.get("pushover_user_key", pushover_key)
            pushover_token = secrets.get("pushover_token", pushover_token)
    if not pushover_key or not pushover_token:
        logger.error(
            "The secrets.yaml file does not exist and/or pushover_key is not provided."
        )
        raise PushoverKeysNotFound(
            "The secrets.yaml file does not exist and/or pushover credentials are not provided."
        )

    conn = http.client.HTTPSConnection("api.pushover.net:443")
    conn.request(
        "POST",
        "/1/messages.json",
        urllib.parse.urlencode(
            {
                "token": pushover_token,
                "user": pushover_key,
                "message": text,
                "html": 1,  # Enable html formatting
            }
        ),
        {"Content-type": "application/x-www-form-urlencoded"},
    )
    response = conn.getresponse()
    logger.info(f"Pushover response status: {response.status}")
    if response.status != 200:
        error_message = f"Pushover notification failed: {response.reason}"
        logger.error(error_message)
        raise PushoverNotificationFailed(error_message)
    else:
        logger.info("Pushover notification sent successfully")


def mail(
    recipient,
    subj,
    text,
    sender_email,
    files=None,
    html=False,
    password=None,
):
    logger.info("Starting mail function")
    if files is None:
        files = []

    if not password:
        raise PasswordNotExists(
            "Password for email sending not found. Set it in the calling "
            "project's .env file and pass it as `password`"
        )

    try:
        _send_email.send_email(
            recipient,
            subj,
            text,
            *files,
            sender_email=sender_email,
            password=password,
            html=html,
        )
    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        raise e


if __name__ == "__main__":
    text = 'Test med html:\n<a href="http://example.com/">word</a>'
    # push_notification(text, secrets_file="./input/secrets.yaml")
    mail(
        "landsverk.vegard@gmail.com",
        "Test email",
        text,
        "landsverk.vegard@gmail.com",
        html=True,
        password=os.environ.get("EMAIL_PASSWORD"),
    )
