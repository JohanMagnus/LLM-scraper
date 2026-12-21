from datetime import UTC, datetime, timedelta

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


def keep(item: dict, config: dict, now: datetime) -> bool:
    """Avgör om en modell från API:t ska med i tabellen.

    Varianter (`:free`, `:batch`, `:tee`) och alias (`~…-latest`) är dubbletter av
    andra modeller och tas alltid bort. Övriga regler styrs av config.
    """
    model_id = item.get("id") or ""
    if not model_id or ":" in model_id or model_id.startswith("~"):
        return False
    providers = config.get("providers")
    if providers and model_id.split("/", 1)[0] not in providers:
        return False
    if config.get("text_only", False):
        outputs = (item.get("architecture") or {}).get("output_modalities") or ["text"]
        if set(outputs) != {"text"}:
            return False
    max_age = config.get("max_age_days")
    if max_age is not None:
        created = item.get("created")
        if not created or now - datetime.fromtimestamp(created, UTC) > timedelta(days=max_age):
            return False
    return True


def parse(payload: dict) -> list[TrackedModel]:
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
                context_length=item.get("context_length"),
                price_in=_price_per_million(pricing.get("prompt")),
                price_out=_price_per_million(pricing.get("completion")),
                url=f"https://openrouter.ai/{model_id}",
            )
        )
    return models


def fetch(client: httpx.Client, config: dict, now: datetime) -> list[TrackedModel]:
    response = client.get(config.get("url", DEFAULT_URL))
    response.raise_for_status()
    payload = response.json()
    return parse({"data": [item for item in payload.get("data", []) if keep(item, config, now)]})
