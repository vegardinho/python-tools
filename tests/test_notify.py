from types import SimpleNamespace

import pytest

from python_tools import notify


def test_push_notification_requires_credentials(tmp_path):
    with pytest.raises(notify.PushoverKeysNotFound):
        notify.push_notification("hello", secrets_file=str(tmp_path / "missing.yaml"))


def test_push_notification_posts_to_pushover(monkeypatch, tmp_path):
    requests = []

    class Response:
        status = 200
        reason = "OK"

    class Connection:
        def __init__(self, host):
            self.host = host

        def request(self, *args):
            requests.append(args)

        def getresponse(self):
            return Response()

    monkeypatch.setattr(notify.http.client, "HTTPSConnection", Connection)

    notify.push_notification(
        "hello",
        pushover_token="token",
        pushover_key="user",
        secrets_file=str(tmp_path / "missing.yaml"),
    )

    assert requests[0][0] == "POST"
    assert "token=token" in requests[0][2]
    assert "message=hello" in requests[0][2]


def test_mail_uses_password_file_and_delegates(monkeypatch, tmp_path):
    password_file = tmp_path / "password"
    password_file.write_text("secret", encoding="utf-8")
    calls = []

    monkeypatch.setattr(
        notify._send_email,
        "send_email",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    notify.mail(
        "to@example.test",
        "Subject",
        "Body",
        "from@example.test",
        pwd_file=str(password_file),
    )

    assert calls[0][0][:3] == (
        "to@example.test",
        "Subject",
        "Body",
    )
    assert calls[0][1]["sender_email"] == "from@example.test"
    assert calls[0][1]["sender_email"] == "from@example.test"


def use_keychain(monkeypatch, stored):
    """Pretend to run on macOS and record Keychain lookups and sent passwords."""
    lookups, sent = [], []

    def get_password(service, account):
        lookups.append((service, account))
        return stored

    monkeypatch.setattr(notify, "os_syst", "Darwin")
    monkeypatch.setattr(
        notify,
        "keyring",
        SimpleNamespace(get_password=get_password),
        raising=False,
    )
    monkeypatch.setattr(
        notify._send_email,
        "send_email",
        lambda *args, **kwargs: sent.append(kwargs["password"]),
    )
    return lookups, sent


def test_mail_prefers_named_keychain_item_over_password_file(monkeypatch, tmp_path):
    password_file = tmp_path / "password"
    password_file.write_text("from-file", encoding="utf-8")
    lookups, sent = use_keychain(monkeypatch, "from-keychain")

    notify.mail(
        "to@example.test",
        "Subject",
        "Body",
        "from@example.test",
        pwd_file=str(password_file),
        keychain_name="item",
    )

    assert lookups == [("item", "from@example.test")]
    assert sent == ["from-keychain"]


@pytest.mark.parametrize("keychain_name", [None, "missing"])
def test_mail_raises_when_no_password_is_found(monkeypatch, tmp_path, keychain_name):
    lookups, sent = use_keychain(monkeypatch, None)

    with pytest.raises(notify.PasswordNotExists):
        notify.mail(
            "to@example.test",
            "Subject",
            "Body",
            "from@example.test",
            pwd_file=str(tmp_path / "missing"),
            keychain_name=keychain_name,
        )

    assert lookups == ([("missing", "from@example.test")] if keychain_name else [])
    assert sent == []


def test_mail_uses_given_password_without_keychain_lookup(monkeypatch, tmp_path):
    lookups, sent = use_keychain(monkeypatch, "from-keychain")

    notify.mail(
        "to@example.test",
        "Subject",
        "Body",
        "from@example.test",
        pwd_file=str(tmp_path / "missing"),
        keychain_name="item",
        password="given",
    )

    assert lookups == []
    assert sent == ["given"]
