from datetime import UTC, datetime

from scraper.sources import lmarena, openrouter

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def test_openrouter_parse_converts_prices_and_provider():
    payload = {
        "data": [
            {
                "id": "openai/gpt-x",
                "name": "OpenAI: GPT-X",
                "created": 1795705284,
                "context_length": 200000,
                "pricing": {"prompt": "0.00000125", "completion": "0.00001"},
            },
            {"id": "openrouter/auto", "name": "Auto Router", "pricing": {"prompt": "-1"}},
            {"name": "saknar id"},
        ]
    }

    gpt, router = openrouter.parse(payload)

    assert (gpt.price_in, gpt.price_out) == (1.25, 10.0)
    assert (gpt.provider, gpt.provider_name) == ("openai", "OpenAI")
    assert gpt.created == datetime.fromtimestamp(1795705284, UTC)
    assert gpt.context_length == 200000
    assert gpt.url == "https://openrouter.ai/openai/gpt-x"
    assert (router.price_in, router.price_out, router.created) == (None, None, None)


def test_keep_filters_variants_providers_modality_and_age():
    config = {"providers": ["openai"], "text_only": True, "max_age_days": 180}
    recent = int(datetime(2026, 11, 1, tzinfo=UTC).timestamp())
    old = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())

    def item(model_id, created=recent, outputs=("text",)):
        return {"id": model_id, "created": created, "architecture": {"output_modalities": outputs}}

    assert openrouter.keep(item("openai/gpt-x"), config, NOW)
    assert not openrouter.keep(item("openai/gpt-x:batch"), config, NOW)
    assert not openrouter.keep(item("~openai/gpt-latest"), config, NOW)
    assert not openrouter.keep(item("tiny/model"), config, NOW)
    assert not openrouter.keep(item("openai/image", outputs=("image", "text")), config, NOW)
    assert not openrouter.keep(item("openai/gpt-old", created=old), config, NOW)
    assert not openrouter.keep(item("openai/gpt-undated", created=None), config, NOW)
    assert openrouter.keep(item("tiny/model", created=old), {}, NOW)


def test_lmarena_name_key_matches_openrouter_names():
    assert lmarena.name_key("Anthropic: Claude Opus 5.5") == lmarena.name_key(
        "Claude Opus 5.5 (High)"
    )
    assert lmarena.name_key("DeepSeek: DeepSeek V4 Pro 0813") == lmarena.name_key("DeepSeek-V4-Pro")
    assert lmarena.name_key("Z.ai: GLM 5.3") == lmarena.name_key("GLM-5.3 (Max)")
    assert lmarena.name_key("OpenAI: GPT-6 Sol Pro") != lmarena.name_key("GPT-6 Sol")


def test_lmarena_parse_keeps_best_variant_in_category():
    rows = [
        {"model_name": "GLM-5.3 (Max)", "rating": 1476.0, "category": "overall"},
        {"model_name": "GLM-5.3", "rating": 1450.0, "category": "overall"},
        {"model_name": "GLM-5.3", "rating": 1600.0, "category": "coding"},
    ]

    assert lmarena.parse(rows) == {"glm5.3": 1476.0}
