import pytest

pytest.importorskip("pyshorteners")
pytest.importorskip("mechanicalsoup")
pytest.importorskip("bs4")

from python_tools.scraper import SiteChangedScraper


def test_scraper_validates_urls(tmp_path):
    scraper = SiteChangedScraper(
        "test",
        str(tmp_path / "secrets.yaml"),
        str(tmp_path / "elements.json"),
        str(tmp_path / "history.txt"),
        str(tmp_path / "searches.yaml"),
        "to@example.test",
    )

    assert scraper._is_valid_url("https://example.test/path")
    assert not scraper._is_valid_url("not a url")


def test_scraper_passes_password_to_error_emails(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "python_tools.scraper.email_errors",
        lambda *args, **kwargs: calls.append(kwargs),
    )
    scraper = SiteChangedScraper(
        "test",
        str(tmp_path / "secrets.yaml"),
        str(tmp_path / "elements.json"),
        str(tmp_path / "history.txt"),
        str(tmp_path / "searches.yaml"),
        "to@example.test",
        email_password="secret",
    )
    monkeypatch.setattr(scraper, "_run_scraper", lambda: None)

    scraper.main()

    assert calls[0]["password"] == "secret"
