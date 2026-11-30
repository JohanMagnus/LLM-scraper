from datetime import UTC, datetime

import httpx

from scraper.models import TrackedModel

DEFAULT_URL = "https://openrouter.ai/api/v1/models"


def _price_per_million(value) -> float | None:
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    # Negativa värden betyder rörligt pris (t.ex. routrar)
    return None if price < 0 else round(price * 1_000_000, 6)


def parse(payload: dict, now: datetime) -> list[TrackedModel]:
    models = []
    for item in payload.get("data", []):
        model_id = item.get("id")
        if not model_id:
            continue
        name = item.get("name") or model_id
        provider = model_id.split("/", 1)[0]
        provider_name = name.split(":", 1)[0].strip() if ":" in name else provider
        created = item.get("created")
        pricing = item.get("pricing") or {}
        models.append(
            TrackedModel(
                id=model_id,
                name=name,
                provider=provider,
                provider_name=provider_name,
                created=datetime.fromtimestamp(created, UTC) if created else None,
                first_seen=now,
                context_length=item.get("context_length"),
                price_in=_price_per_million(pricing.get("prompt")),
                price_out=_price_per_million(pricing.get("completion")),
                modality=(item.get("architecture") or {}).get("modality"),
                hf_id=item.get("hugging_face_id") or None,
                url=f"https://openrouter.ai/{model_id}",
            )
        )
    return models


def fetch(client: httpx.Client, config: dict, now: datetime) -> list[TrackedModel]:
    response = client.get(config.get("url", DEFAULT_URL))
    response.raise_for_status()
    return parse(response.json(), now)
