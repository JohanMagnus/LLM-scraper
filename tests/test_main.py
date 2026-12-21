import io
import json
from datetime import UTC, datetime, timedelta

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from scraper import main

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def openrouter_payload(*models: tuple[str, str]) -> dict:
    return {
        "data": [
            {"id": mid, "name": mid, "pricing": {"prompt": price, "completion": price}}
            for mid, price in models
        ]
    }


def arena_parquet(*rows: tuple[str, float]) -> bytes:
    table = pa.Table.from_pylist(
        [{"model_name": name, "rating": rating, "category": "overall"} for name, rating in rows]
    )
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    return buffer.getvalue()


class FakeApi:
    def __init__(self):
        self.payload = openrouter_payload(("a/one", "0.000001"), ("a/two", "0.000002"))
        self.status = 200
        self.arena = arena_parquet(("A One (High)", 1400.0), ("A One", 1390.0))
        self.arena_status = 200

    def client(self) -> httpx.Client:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "arena.test":
                return httpx.Response(self.arena_status, content=self.arena)
            return httpx.Response(self.status, json=self.payload)

        return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def project(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    sources = {
        "openrouter": {"url": "https://api.test/models"},
        "lmarena": {"url": "https://arena.test/latest.parquet"},
    }
    (config / "sources.yaml").write_text(yaml.safe_dump(sources), encoding="utf-8")
    api = FakeApi()

    def run(now=NOW, **kwargs):
        return main.run(tmp_path / "data", config, now=now, client=api.client(), **kwargs)

    def read(name: str) -> dict:
        return json.loads((tmp_path / "data" / name).read_text(encoding="utf-8"))

    return api, run, read


def test_run_saves_models_and_status(project):
    _, run, read = project

    assert run() == 0

    models = read("models.json")["models"]
    assert [m["id"] for m in models] == ["a/one", "a/two"]
    assert [m["price_in"] for m in models] == [1.0, 2.0]
    assert [m["rating"] for m in models] == [1400.0, None]
    status = read("meta.json")["sources"]["openrouter"]
    assert status["ok"] is True and status["count"] == 2
    assert read("meta.json")["sources"]["lmarena"]["ok"] is True


def test_failed_ratings_keep_previous_ratings(project):
    api, run, read = project
    run()
    api.arena_status = 500

    assert run(now=NOW + timedelta(hours=6)) == 0

    assert [m["rating"] for m in read("models.json")["models"]] == [1400.0, None]
    assert read("meta.json")["sources"]["lmarena"]["ok"] is False


def test_failure_keeps_previous_models(project):
    api, run, read = project
    run()
    api.status = 500

    assert run(now=NOW + timedelta(hours=6)) == 1

    status = read("meta.json")["sources"]["openrouter"]
    assert status["ok"] is False and "500" in status["error"]
    assert datetime.fromisoformat(status["last_success"]) == NOW
    assert len(read("models.json")["models"]) == 2


def test_empty_response_counts_as_failure(project):
    api, run, read = project
    api.payload = {"data": []}

    assert run() == 1
    assert read("meta.json")["sources"]["openrouter"]["ok"] is False


def test_dry_run_writes_nothing(project, tmp_path):
    _, run, _ = project

    run(dry_run=True)

    assert not (tmp_path / "data").exists()
