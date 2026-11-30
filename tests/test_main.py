import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import yaml

from scraper import main, notify

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
SMTP_ENV = {"SMTP_HOST": "smtp.example.com", "ALERT_EMAIL_TO": "me@example.com, you@example.com"}

SOURCES = {
    "openrouter": {"url": "https://api.test/models"},
    "huggingface": {"url": "https://hf.test/models", "pipeline_tags": ["text-generation"]},
    "blogs": {"feeds": [{"provider": "Acme", "type": "rss", "url": "https://blog.test/rss.xml"}]},
}
ALERTS = {
    "rules": [
        {"name": "Ny modell", "type": "new_model"},
        {"name": "Pris", "type": "price_change", "min_percent": 10},
        {"name": "Släpp", "type": "keyword", "sources": ["posts"], "keywords": ["model"]},
    ]
}


def openrouter_payload(*models: tuple[str, str]) -> dict:
    return {
        "data": [
            {"id": mid, "name": mid, "pricing": {"prompt": price, "completion": price}}
            for mid, price in models
        ]
    }


def rss(*titles: str) -> str:
    items = "".join(
        f"<item><title>{t}</title><link>https://blog.test/{t.replace(' ', '-')}</link>"
        "<pubDate>Sun, 29 Nov 2026 10:00:00 GMT</pubDate></item>"
        for t in titles
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'


class FakeWeb:
    def __init__(self):
        self.models = openrouter_payload(("a/one", "0.000001"), ("a/two", "0.000002"))
        self.posts = rss("Company news")
        self.openrouter_status = 200

    def client(self) -> httpx.Client:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            if request.url.host == "api.test":
                return httpx.Response(self.openrouter_status, json=self.models)
            if request.url.host == "hf.test":
                return httpx.Response(200, json=[{"id": "acme/hf", "likes": 1}])
            return httpx.Response(200, text=self.posts)

        return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def project(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.mkdir()
    (config / "sources.yaml").write_text(yaml.safe_dump(SOURCES), encoding="utf-8")
    (config / "alerts.yaml").write_text(yaml.safe_dump(ALERTS), encoding="utf-8")
    sent = []
    monkeypatch.setattr(notify, "send", lambda message, settings: sent.append(message))
    web = FakeWeb()

    def run(now=NOW, env=SMTP_ENV, **kwargs):
        return main.run(tmp_path / "data", config, env=env, now=now, client=web.client(), **kwargs)

    def read(name: str) -> dict:
        return json.loads((tmp_path / "data" / name).read_text(encoding="utf-8"))

    return web, run, read, sent


def test_first_run_seeds_data_without_alerts(project):
    _, run, read, sent = project

    assert run() == 0

    assert [m["id"] for m in read("models.json")["models"]] == ["a/one", "a/two"]
    assert len(read("posts.json")["posts"]) == 1
    assert read("alerts.json")["alerts"] == []
    assert all(s["ok"] for s in read("meta.json")["sources"].values())
    assert sent == []


def test_second_run_alerts_and_emails_once(project):
    web, run, read, sent = project
    run()
    web.models = openrouter_payload(("a/one", "0.0000005"), ("a/two", "0.000002"), ("b/new", "0"))
    web.posts = rss("Company news", "Introducing Model Z")
    later = NOW + timedelta(hours=6)

    assert run(now=later) == 0

    alerts = read("alerts.json")["alerts"]
    assert sorted(a["title"] for a in alerts) == [
        "Acme: Introducing Model Z",
        "Ny modell: b/new",
        "Prisändring: a/one",
    ]
    assert all(a["emailed"] for a in alerts)
    (message,) = sent
    assert message["Subject"] == "[LLM-tracker] 3 nya larm"
    assert message["To"] == "me@example.com, you@example.com"
    assert [p["price_in"] for p in read("price_history.json")["history"]["a/one"]] == [1.0, 0.5]

    run(now=later + timedelta(hours=6))
    assert len(sent) == 1
    assert len(read("alerts.json")["alerts"]) == 3


def test_failed_email_is_retried_next_run(project, monkeypatch):
    web, run, read, sent = project
    run()
    web.models = openrouter_payload(("a/one", "0.000001"), ("a/two", "0.000002"), ("b/new", "0"))

    def fail(message, settings):
        raise OSError("smtp nere")

    with monkeypatch.context() as patch:
        patch.setattr(notify, "send", fail)
        assert run(now=NOW + timedelta(hours=6)) == 0
    assert [a["emailed"] for a in read("alerts.json")["alerts"]] == [False]

    run(now=NOW + timedelta(hours=12))

    assert len(sent) == 1
    assert [a["emailed"] for a in read("alerts.json")["alerts"]] == [True]


def test_failing_source_keeps_previous_data_and_other_sources_continue(project):
    web, run, read, _ = project
    run()
    web.openrouter_status = 500
    web.posts = rss("Company news", "Another post")
    later = NOW + timedelta(hours=6)

    assert run(now=later) == 0

    status = read("meta.json")["sources"]["openrouter"]
    assert status["ok"] is False and "500" in status["error"]
    assert datetime.fromisoformat(status["last_success"]) == NOW
    assert len(read("models.json")["models"]) == 2
    assert all(m["active"] for m in read("models.json")["models"])
    assert len(read("posts.json")["posts"]) == 2


def test_dry_run_writes_nothing_and_sends_nothing(project, tmp_path, capsys):
    web, run, _, sent = project
    run()
    before = (tmp_path / "data" / "models.json").read_text(encoding="utf-8")
    web.models = openrouter_payload(("a/one", "0.000001"), ("b/new", "0"))

    run(now=NOW + timedelta(hours=6), dry_run=True)

    assert (tmp_path / "data" / "models.json").read_text(encoding="utf-8") == before
    assert sent == []
    assert "Ny modell: b/new" in capsys.readouterr().out


def test_no_email_without_smtp_configuration(project):
    web, run, read, sent = project
    run(env={})
    web.models = openrouter_payload(("a/one", "0.000001"), ("a/two", "0.000002"), ("b/new", "0"))

    assert run(now=NOW + timedelta(hours=6), env={}) == 0

    assert sent == []
    assert [a["emailed"] for a in read("alerts.json")["alerts"]] == [False]


def test_smtp_settings_from_env():
    assert notify.SmtpSettings.from_env({"SMTP_HOST": "smtp.example.com"}) is None

    settings = notify.SmtpSettings.from_env(SMTP_ENV | {"SMTP_USER": "bot@example.com"})

    assert (settings.port, settings.sender) == (587, "bot@example.com")
    assert settings.recipients == ["me@example.com", "you@example.com"]
