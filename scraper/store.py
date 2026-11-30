import json
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from scraper.models import HFModel, Post, PriceChange, PricePoint, TrackedModel

POST_RETENTION_DAYS = 365


def load_list[T: BaseModel](path: Path, key: str, model: type[T]) -> list[T]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return TypeAdapter(list[model]).validate_python(payload.get(key, []))


def load_price_history(path: Path) -> dict[str, list[PricePoint]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return TypeAdapter(dict[str, list[PricePoint]]).validate_python(payload.get("history", {}))


def save(path: Path, generated_at: datetime, key: str, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": generated_at, key: value}
    text = TypeAdapter(dict).dump_json(payload, indent=1).decode("utf-8")
    path.write_text(text + "\n", encoding="utf-8")


def merge_models(
    previous: list[TrackedModel], fetched: list[TrackedModel]
) -> tuple[list[TrackedModel], list[TrackedModel], list[PriceChange]]:
    """Returnerar (alla modeller, nya modeller, prisändringar).

    Första körningen (ingen tidigare data) rapporterar inga nya modeller.
    Modeller som försvunnit från källan behålls som inaktiva.
    """
    remaining = {m.id: m for m in previous}
    merged, new, changes = [], [], []
    for model in fetched:
        old = remaining.pop(model.id, None)
        if old is None:
            if previous:
                new.append(model)
        else:
            model = model.model_copy(update={"first_seen": old.first_seen})
            if old.active and (old.price_in, old.price_out) != (model.price_in, model.price_out):
                changes.append(PriceChange(model=model, old_in=old.price_in, old_out=old.price_out))
        merged.append(model)
    merged.extend(old.model_copy(update={"active": False}) for old in remaining.values())
    return merged, new, changes


def update_price_history(
    history: dict[str, list[PricePoint]], fetched: list[TrackedModel], now: datetime
) -> dict[str, list[PricePoint]]:
    """Lägger till en punkt per modell bara när priset ändrats."""
    for model in fetched:
        if model.price_in is None and model.price_out is None:
            continue
        points = history.setdefault(model.id, [])
        if not points or (points[-1].price_in, points[-1].price_out) != (
            model.price_in,
            model.price_out,
        ):
            points.append(PricePoint(date=now, price_in=model.price_in, price_out=model.price_out))
    return history


def merge_hf(previous: list[HFModel], fetched: list[HFModel]) -> list[HFModel]:
    first_seen = {m.id: m.first_seen for m in previous}
    return [
        m.model_copy(update={"first_seen": first_seen[m.id]}) if m.id in first_seen else m
        for m in fetched
    ]


def merge_posts(
    previous: list[Post], fetched: list[Post], now: datetime
) -> tuple[list[Post], list[Post]]:
    """Returnerar (alla inlägg, nya inlägg).

    En blogg som saknar tidigare inlägg (första körningen eller nyligen tillagd)
    rapporterar inga nya inlägg.
    """
    remaining = {p.id: p for p in previous}
    seeded = {p.provider for p in previous}
    merged, new = [], []
    for post in fetched:
        old = remaining.pop(post.id, None)
        if old is not None:
            post = post.model_copy(update={"first_seen": old.first_seen})
        elif post.provider in seeded:
            new.append(post)
        merged.append(post)
    cutoff = now - timedelta(days=POST_RETENTION_DAYS)
    merged.extend(p for p in remaining.values() if (p.published or p.first_seen) >= cutoff)
    merged.sort(key=lambda p: p.published or p.first_seen, reverse=True)
    return merged, new
