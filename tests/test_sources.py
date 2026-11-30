from datetime import UTC, datetime

from scraper.sources import blogs, huggingface, openrouter

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Blog</title>
<item><title>Old post</title><link>https://example.com/old</link>
  <pubDate>Mon, 02 Nov 2026 10:00:00 GMT</pubDate><description>Old</description></item>
<item><title>Introducing Model X</title><link>https://example.com/model-x</link>
  <pubDate>Fri, 27 Nov 2026 09:30:00 GMT</pubDate>
  <description>&lt;p&gt;Our &lt;b&gt;best&lt;/b&gt;   model yet.&lt;/p&gt;</description></item>
<item><title>Middle post</title><link>https://example.com/middle</link>
  <pubDate>Tue, 10 Nov 2026 10:00:00 GMT</pubDate></item>
<item><title></title><link>https://example.com/untitled</link></item>
</channel></rss>"""

HTML = """<html><body>
<nav><a href="/news/announcements">Announcements</a></nav>
<section>
  <article>
    <header><a href="/news/announcements">Announcements</a><time>Nov 9, 2026</time></header>
    <a href="/news/model-y?utm=1"><img alt="x"></a>
    <a href="/news/model-y"><h3>Introducing  Model Y</h3><p>A faster model.</p></a>
  </article>
  <article>
    <a href="https://example.com/news/policy">
      <h3>Policy update</h3><time dateTime="2026-10-18">Oct 18, 2026</time>
    </a>
  </article>
  <article><a href="/news/no-date"><h4>No date here</h4></a></article>
  <a href="/research/paper"><h3>Not news</h3></a>
</section>
</body></html>"""


def test_openrouter_parse_converts_prices_and_provider():
    payload = {
        "data": [
            {
                "id": "openai/gpt-x",
                "name": "OpenAI: GPT-X",
                "created": 1795705284,
                "context_length": 200000,
                "pricing": {"prompt": "0.00000125", "completion": "0.00001"},
                "architecture": {"modality": "text->text"},
            },
            {"id": "openrouter/auto", "name": "Auto Router", "pricing": {"prompt": "-1"}},
            {"name": "saknar id"},
        ]
    }

    gpt, router = openrouter.parse(payload, NOW)

    assert (gpt.price_in, gpt.price_out) == (1.25, 10.0)
    assert (gpt.provider, gpt.provider_name) == ("openai", "OpenAI")
    assert gpt.created == datetime.fromtimestamp(1795705284, UTC)
    assert gpt.url == "https://openrouter.ai/openai/gpt-x"
    assert (router.price_in, router.price_out, router.created) == (None, None, None)
    assert router.provider_name == "openrouter"


def test_huggingface_parse():
    payload = [
        {
            "id": "acme/model",
            "likes": 12,
            "downloads": 3400,
            "trendingScore": 55,
            "createdAt": "2026-11-24T16:32:20.000Z",
            "pipeline_tag": "text-generation",
        }
    ]

    (model,) = huggingface.parse(payload, NOW)

    assert (model.author, model.likes, model.trending_score) == ("acme", 12, 55)
    assert model.created == datetime(2026, 11, 24, 16, 32, 20, tzinfo=UTC)


def test_parse_rss_keeps_newest_and_cleans_summary():
    posts = blogs.parse_rss(RSS, "Acme", NOW, max_items=2)

    assert [p.title for p in posts] == ["Introducing Model X", "Middle post"]
    assert posts[0].published == datetime(2026, 11, 27, 9, 30, tzinfo=UTC)
    assert posts[0].summary == "Our best model yet."
    assert posts[0].id == posts[0].url == "https://example.com/model-x"


def test_parse_html_finds_articles_titles_and_dates():
    posts = blogs.parse_html(
        HTML, "https://example.com/news", r"^/news/[^/]+$", "Acme", NOW, max_items=10
    )

    by_url = {p.url: p for p in posts}
    assert set(by_url) == {
        "https://example.com/news/model-y",
        "https://example.com/news/policy",
        "https://example.com/news/no-date",
    }
    model_y = by_url["https://example.com/news/model-y"]
    assert model_y.title == "Introducing Model Y"
    assert model_y.summary == "A faster model."
    # Datumet ligger utanför länken, i artikelns header
    assert model_y.published == datetime(2026, 11, 9, tzinfo=UTC)
    assert by_url["https://example.com/news/policy"].published == datetime(2026, 10, 18, tzinfo=UTC)
    assert by_url["https://example.com/news/no-date"].published is None
