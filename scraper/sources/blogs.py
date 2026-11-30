import logging
import re
from calendar import timegm
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from scraper.models import Post

log = logging.getLogger(__name__)

ROBOTS_AGENT = "llm-tracker"
DATE_FORMATS = ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d")
HEADINGS = "h1, h2, h3, h4, h5"
SUMMARY_LENGTH = 300


def _clean_text(html: str) -> str:
    text = HTMLParser(html).text(separator=" ") if "<" in html else html
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= SUMMARY_LENGTH else text[: SUMMARY_LENGTH - 1].rstrip() + "…"


def _newest(posts: list[Post], max_items: int) -> list[Post]:
    if posts and all(p.published for p in posts):
        posts = sorted(posts, key=lambda p: p.published, reverse=True)
    return posts[:max_items]


def parse_rss(content: bytes | str, provider: str, now: datetime, max_items: int) -> list[Post]:
    posts = []
    for entry in feedparser.parse(content).entries:
        link = entry.get("link")
        title = (entry.get("title") or "").strip()
        if not link or not title:
            continue
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        posts.append(
            Post(
                id=link,
                provider=provider,
                title=title,
                url=link,
                published=datetime.fromtimestamp(timegm(parsed), UTC) if parsed else None,
                first_seen=now,
                summary=_clean_text(entry.get("summary") or ""),
            )
        )
    return _newest(posts, max_items)


def _parse_date(node: Node) -> datetime | None:
    candidates = [node.attributes.get("datetime") or "", node.text(strip=True)]
    for value in filter(None, candidates):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            parsed = None
            for fmt in DATE_FORMATS:
                try:
                    parsed = datetime.strptime(value, fmt)
                    break
                except ValueError:
                    continue
        if parsed:
            return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    return None


def parse_html(
    html: str, base_url: str, link_pattern: str, provider: str, now: datetime, max_items: int
) -> list[Post]:
    """Hittar artiklar via länkar vars sökväg matchar link_pattern.

    Rubrik tas från en rubriktagg i länken och datum från en <time>-tagg i länken
    eller i närmaste omslutande element som bara hör till den artikeln.
    """
    pattern = re.compile(link_pattern)

    def article_url(anchor: Node) -> str | None:
        parts = urlsplit(urljoin(base_url, anchor.attributes.get("href") or ""))
        if not pattern.search(parts.path):
            return None
        return f"{parts.scheme}://{parts.netloc}{parts.path}"

    anchors = [(a, url) for a in HTMLParser(html).css("a[href]") if (url := article_url(a))]

    # Bara länkar med rubrik räknas som artiklar (inte t.ex. kategorilänkar)
    found: dict[str, dict] = {}
    for anchor, url in anchors:
        if heading := anchor.css_first(HEADINGS):
            title = re.sub(r"\s+", " ", heading.text(separator=" ")).strip()
            if title:
                found.setdefault(url, {"title": title, "summary": "", "published": None})

    def find_time(anchor: Node, url: str) -> Node | None:
        node = anchor
        for _ in range(5):
            if time_node := node.css_first("time"):
                return time_node
            node = node.parent
            if node is None:
                break
            articles = {u for a in node.css("a[href]") if (u := article_url(a)) in found}
            if articles != {url}:
                break
        return None

    for anchor, url in anchors:
        item = found.get(url)
        if item is None:
            continue
        if not item["summary"] and (paragraph := anchor.css_first("p")):
            item["summary"] = _clean_text(paragraph.text(separator=" "))
        if not item["published"] and (time_node := find_time(anchor, url)):
            item["published"] = _parse_date(time_node)

    posts = [
        Post(id=url, provider=provider, url=url, first_seen=now, **item)
        for url, item in found.items()
    ]
    return _newest(posts, max_items)


def allowed_by_robots(client: httpx.Client, url: str) -> bool:
    parts = urlsplit(url)
    try:
        response = client.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
    except httpx.HTTPError:
        return True
    if response.status_code >= 400:
        return True
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(ROBOTS_AGENT, url)


def fetch_feed(client: httpx.Client, feed: dict, now: datetime, max_items: int) -> list[Post]:
    url, provider = feed["url"], feed["provider"]
    if not allowed_by_robots(client, url):
        raise RuntimeError(f"robots.txt tillåter inte {url}")
    response = client.get(url)
    response.raise_for_status()
    if feed.get("type", "rss") == "html":
        posts = parse_html(response.text, url, feed["link_pattern"], provider, now, max_items)
    else:
        posts = parse_rss(response.content, provider, now, max_items)
    if not posts:
        raise RuntimeError("inga inlägg hittades (sidans struktur kan ha ändrats)")
    return posts


def fetch(client: httpx.Client, config: dict, now: datetime) -> tuple[list[Post], dict[str, str]]:
    """Hämtar alla bloggar. Ett fel i en blogg stoppar inte de andra."""
    posts: list[Post] = []
    errors: dict[str, str] = {}
    max_items = config.get("max_items", 30)
    for feed in config.get("feeds", []):
        if feed.get("enabled", True) is False:
            continue
        try:
            posts.extend(fetch_feed(client, feed, now, max_items))
        except Exception as exc:  # noqa: BLE001
            message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            log.warning("Blogg %s misslyckades: %s", feed.get("provider"), message)
            errors[feed.get("provider", feed.get("url", "?"))] = message
    return posts, errors
