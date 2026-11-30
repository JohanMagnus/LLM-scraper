from datetime import UTC, datetime, timedelta

from scraper import alerts, store
from scraper.models import Alert, HFModel, Post, PriceChange, TrackedModel

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(days=3)


def model(model_id: str, price_in=1.0, price_out=2.0, first_seen=NOW, **extra) -> TrackedModel:
    provider = model_id.split("/")[0]
    return TrackedModel(
        id=model_id,
        name=extra.pop("name", model_id),
        provider=provider,
        provider_name=provider,
        first_seen=first_seen,
        price_in=price_in,
        price_out=price_out,
        url=f"https://openrouter.ai/{model_id}",
        **extra,
    )


def post(url: str, provider="Acme", title="Title", published=NOW, first_seen=NOW) -> Post:
    return Post(
        id=url, provider=provider, title=title, url=url, published=published, first_seen=first_seen
    )


def hf(model_id: str, likes: int, age_days: int) -> HFModel:
    return HFModel(
        id=model_id,
        author="a",
        likes=likes,
        created=NOW - timedelta(days=age_days),
        first_seen=NOW,
        url=f"https://huggingface.co/{model_id}",
    )


def evaluate(rules, **overrides):
    context = {"new_models": [], "price_changes": [], "new_posts": [], "hf_models": [], "now": NOW}
    return alerts.evaluate(rules, **(context | overrides))


def test_merge_models_first_run_reports_nothing_new():
    merged, new, changes = store.merge_models([], [model("a/one"), model("a/two")])

    assert len(merged) == 2
    assert new == [] and changes == []


def test_merge_models_detects_new_changed_and_removed():
    previous = [
        model("a/same", first_seen=EARLIER),
        model("a/cheaper", price_in=4.0, price_out=8.0, first_seen=EARLIER),
        model("a/gone", first_seen=EARLIER),
    ]
    fetched = [model("a/same"), model("a/cheaper", price_in=2.0, price_out=8.0), model("b/new")]

    merged, new, changes = store.merge_models(previous, fetched)

    by_id = {m.id: m for m in merged}
    assert [m.id for m in new] == ["b/new"]
    assert by_id["a/same"].first_seen == EARLIER
    assert by_id["a/gone"].active is False
    (change,) = changes
    assert (change.model.id, change.old_in, change.model.price_in) == ("a/cheaper", 4.0, 2.0)
    assert change.percent == 50


def test_price_history_only_grows_when_price_changes():
    history = store.update_price_history({}, [model("a/one")], EARLIER)
    history = store.update_price_history(history, [model("a/one")], NOW - timedelta(days=1))
    history = store.update_price_history(history, [model("a/one", price_in=0.5)], NOW)
    history = store.update_price_history(history, [model("a/unknown", None, None)], NOW)

    assert [(p.date, p.price_in) for p in history["a/one"]] == [(EARLIER, 1.0), (NOW, 0.5)]
    assert "a/unknown" not in history


def test_merge_posts_only_reports_new_for_known_blogs():
    previous = [post("https://a/1", first_seen=EARLIER), post("https://a/2", first_seen=EARLIER)]
    fetched = [
        post("https://a/2"),
        post("https://a/3"),
        post("https://b/1", provider="NewBlog"),
    ]

    merged, new = store.merge_posts(previous, fetched, NOW)

    assert [p.id for p in new] == ["https://a/3"]
    assert {p.id for p in merged} == {"https://a/1", "https://a/2", "https://a/3", "https://b/1"}
    assert next(p for p in merged if p.id == "https://a/2").first_seen == EARLIER


def test_new_model_rule_filters_on_provider():
    rules = [{"name": "Stora", "type": "new_model", "providers": ["OpenAI"]}]

    result = evaluate(rules, new_models=[model("openai/gpt-x"), model("tiny/llm")])

    assert [a.title for a in result] == ["Ny modell: openai/gpt-x"]
    assert result[0].url == "https://openrouter.ai/openai/gpt-x"


def test_price_change_rule_respects_threshold_and_free_to_paid():
    rules = [{"name": "Pris", "type": "price_change", "min_percent": 10}]
    changes = [
        PriceChange(model=model("a/small", price_in=1.05), old_in=1.0, old_out=2.0),
        PriceChange(model=model("a/big", price_in=0.5), old_in=1.0, old_out=2.0),
        PriceChange(model=model("a/paid", price_in=1.0, price_out=0.0), old_in=0.0, old_out=0.0),
    ]

    result = evaluate(rules, price_changes=changes)

    assert [a.title for a in result] == ["Prisändring: a/big", "Prisändring: a/paid"]
    assert "$1 → $0.5" in result[0].message and "50 %" in result[0].message
    assert "gratis till betald" in result[1].message


def test_keyword_rule_matches_posts_and_models_but_skips_old_posts():
    rules = [{"name": "Släpp", "type": "keyword", "keywords": ["gpt", "claude"]}]
    posts = [
        post("https://a/new", title="Introducing GPT-X"),
        post("https://a/old", title="GPT retrospective", published=NOW - timedelta(days=60)),
        post("https://a/undated", title="Claude update", published=None),
        post("https://a/other", title="Company news"),
    ]

    result = evaluate(rules, new_posts=posts, new_models=[model("x/claude-9"), model("x/other")])

    assert sorted(a.url for a in result) == [
        "https://a/new",
        "https://a/undated",
        "https://openrouter.ai/x/claude-9",
    ]

    posts_only = evaluate([rules[0] | {"sources": ["posts"]}], new_models=[model("x/claude-9")])
    assert posts_only == []


def test_hf_likes_rule_requires_likes_and_recent_creation():
    rules = [{"name": "HF", "type": "hf_likes", "min_likes": 500, "max_age_days": 14}]
    models = [hf("a/hot", 900, 3), hf("a/old", 5000, 40), hf("a/quiet", 20, 1)]

    result = evaluate(rules, hf_models=models)

    assert [a.title for a in result] == ["Trendar på Hugging Face: a/hot"]


def test_invalid_and_disabled_rules_are_skipped():
    rules = [
        {"name": "Okänd", "type": "nope"},
        {"type": "new_model"},
        {"name": "Av", "type": "new_model", "enabled": False},
    ]

    assert evaluate(rules, new_models=[model("a/one")]) == []


def test_merge_alerts_dedupes_and_drops_old():
    def alert(alert_id: str, age_days: int) -> Alert:
        triggered = NOW - timedelta(days=age_days)
        return Alert(
            id=alert_id, rule="r", type="t", title=alert_id, message="", triggered_at=triggered
        )

    existing = [alert("seen", 1), alert("ancient", alerts.RETENTION_DAYS + 1)]

    merged = alerts.merge(existing, [alert("seen", 0), alert("fresh", 0)], NOW)

    assert [a.id for a in merged] == ["fresh", "seen"]
    assert merged[1].triggered_at == NOW - timedelta(days=1)
