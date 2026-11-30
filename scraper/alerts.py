import hashlib
import logging
from datetime import datetime, timedelta

from scraper.models import Alert, HFModel, Post, PriceChange, TrackedModel

log = logging.getLogger(__name__)

RETENTION_DAYS = 90
DEFAULT_MAX_POST_AGE_DAYS = 14


def _alert(rule: dict, key: str, title: str, message: str, url: str, now: datetime) -> Alert:
    digest = hashlib.sha1(f"{rule['name']}|{key}".encode()).hexdigest()[:16]
    return Alert(
        id=digest,
        rule=rule["name"],
        type=rule["type"],
        title=title,
        message=message,
        url=url,
        triggered_at=now,
    )


def _price(value: float | None) -> str:
    return "okänt" if value is None else f"${value:g}"


def _matches(text: str, keywords: list[str]) -> str | None:
    lowered = text.lower()
    return next((k for k in keywords if k.lower() in lowered), None)


def _new_model(rule, *, new_models: list[TrackedModel], now, **_) -> list[Alert]:
    providers = {p.lower() for p in rule.get("providers") or []}
    return [
        _alert(
            rule,
            m.id,
            f"Ny modell: {m.name}",
            f"Inpris {_price(m.price_in)}, utpris {_price(m.price_out)} per miljon tokens. "
            f"Kontext: {m.context_length or 'okänd'} tokens.",
            m.url,
            now,
        )
        for m in new_models
        if not providers or m.provider.lower() in providers
    ]


def _price_change(rule, *, price_changes: list[PriceChange], now, **_) -> list[Alert]:
    alerts = []
    for change in price_changes:
        if change.percent < rule.get("min_percent", 0):
            continue
        m = change.model
        free_to_paid = change.percent == float("inf")
        percent = "gratis till betald" if free_to_paid else f"{change.percent:.0f} %"
        alerts.append(
            _alert(
                rule,
                f"{m.id}|{now.date()}|{m.price_in}|{m.price_out}",
                f"Prisändring: {m.name}",
                f"Inpris {_price(change.old_in)} → {_price(m.price_in)}, "
                f"utpris {_price(change.old_out)} → {_price(m.price_out)} "
                f"per miljon tokens ({percent}).",
                m.url,
                now,
            )
        )
    return alerts


def _keyword(rule, *, new_models: list[TrackedModel], new_posts: list[Post], now, **_):
    keywords = rule.get("keywords") or []
    sources = rule.get("sources") or ["posts", "models"]
    max_age = timedelta(days=rule.get("max_post_age_days", DEFAULT_MAX_POST_AGE_DAYS))
    alerts = []
    if "posts" in sources:
        for post in new_posts:
            # Gamla inlägg kan dyka upp som "nya" när en sida ändras
            if post.published and now - post.published > max_age:
                continue
            if keyword := _matches(f"{post.title} {post.summary}", keywords):
                alerts.append(
                    _alert(
                        rule,
                        post.id,
                        f"{post.provider}: {post.title}",
                        f'Matchar nyckelordet "{keyword}". {post.summary}'.strip(),
                        post.url,
                        now,
                    )
                )
    if "models" in sources:
        for m in new_models:
            if keyword := _matches(f"{m.name} {m.id}", keywords):
                alerts.append(
                    _alert(
                        rule,
                        m.id,
                        f"Ny modell: {m.name}",
                        f'Matchar nyckelordet "{keyword}".',
                        m.url,
                        now,
                    )
                )
    return alerts


def _hf_likes(rule, *, hf_models: list[HFModel], now, **_) -> list[Alert]:
    max_age = timedelta(days=rule.get("max_age_days", 14))
    return [
        _alert(
            rule,
            m.id,
            f"Trendar på Hugging Face: {m.id}",
            f"{m.likes} likes och {m.downloads} nedladdningar, "
            f"skapad {m.created.date().isoformat()}.",
            m.url,
            now,
        )
        for m in hf_models
        if m.created and now - m.created <= max_age and m.likes >= rule.get("min_likes", 0)
    ]


RULE_TYPES = {
    "new_model": _new_model,
    "price_change": _price_change,
    "keyword": _keyword,
    "hf_likes": _hf_likes,
}


def evaluate(
    rules: list[dict],
    *,
    new_models: list[TrackedModel],
    price_changes: list[PriceChange],
    new_posts: list[Post],
    hf_models: list[HFModel],
    now: datetime,
) -> list[Alert]:
    alerts: dict[str, Alert] = {}
    for rule in rules:
        handler = RULE_TYPES.get(rule.get("type"))
        if not handler or not rule.get("name"):
            log.warning("Hoppar över ogiltig larmregel: %r", rule)
            continue
        if rule.get("enabled", True) is False:
            continue
        for alert in handler(
            rule,
            new_models=new_models,
            price_changes=price_changes,
            new_posts=new_posts,
            hf_models=hf_models,
            now=now,
        ):
            alerts.setdefault(alert.id, alert)
    return list(alerts.values())


def merge(existing: list[Alert], candidates: list[Alert], now: datetime) -> list[Alert]:
    """Lägger till larm som inte redan utlösts och rensar gamla. Nyast först."""
    known = {a.id for a in existing}
    cutoff = now - timedelta(days=RETENTION_DAYS)
    merged = [a for a in candidates if a.id not in known] + existing
    return [a for a in merged if a.triggered_at >= cutoff]
