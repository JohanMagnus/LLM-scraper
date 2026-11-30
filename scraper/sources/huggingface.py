from datetime import datetime

import httpx

from scraper.models import HFModel

DEFAULT_URL = "https://huggingface.co/api/models"


def parse(payload: list[dict], now: datetime) -> list[HFModel]:
    models = []
    for item in payload:
        model_id = item.get("id")
        if not model_id:
            continue
        models.append(
            HFModel(
                id=model_id,
                author=model_id.split("/", 1)[0],
                likes=item.get("likes") or 0,
                downloads=item.get("downloads") or 0,
                trending_score=item.get("trendingScore") or 0,
                created=item.get("createdAt"),
                first_seen=now,
                pipeline_tag=item.get("pipeline_tag"),
                url=f"https://huggingface.co/{model_id}",
            )
        )
    return models


def fetch(client: httpx.Client, config: dict, now: datetime) -> list[HFModel]:
    """Hämtar de mest trendande modellerna per pipeline-tagg."""
    by_id: dict[str, HFModel] = {}
    for tag in config.get("pipeline_tags", ["text-generation"]):
        response = client.get(
            config.get("url", DEFAULT_URL),
            params={
                "pipeline_tag": tag,
                "sort": "trendingScore",
                "direction": -1,
                "limit": config.get("limit", 40),
            },
        )
        response.raise_for_status()
        for model in parse(response.json(), now):
            by_id.setdefault(model.id, model)
    return sorted(by_id.values(), key=lambda m: m.trending_score, reverse=True)
