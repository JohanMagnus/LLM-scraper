"""Betyg (Elo) från LMArenas officiella dataset på Hugging Face."""

import io
import re

import httpx
import pyarrow.parquet as pq

DATASET_URL = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/resolve/main"


def name_key(name: str) -> str:
    """Normaliserar ett modellnamn så att OpenRouter och LMArena kan matchas.

    "Anthropic: Claude Opus 5.5" och "Claude Opus 5.5 (High)" ger båda "claudeopus5.5".
    Datumsuffix som "0813" eller "(20251101)" tas bort.
    """
    name = name.split(":", 1)[1] if ":" in name else name
    name = re.sub(r"\([^)]*\)", " ", name)
    name = re.sub(r"[\s-]\d{4}(\d{4})?\s*$", " ", name.strip())
    return re.sub(r"[^a-z0-9.]", "", name.lower())


def parse(rows: list[dict], category: str = "overall") -> dict[str, float]:
    """Bästa betyget per normaliserat namn; varianter som "(High)" och "(Max)" slås ihop."""
    ratings: dict[str, float] = {}
    for row in rows:
        name, rating = row.get("model_name"), row.get("rating")
        if row.get("category") != category or not name or rating is None:
            continue
        key = name_key(name)
        ratings[key] = max(ratings.get(key, rating), rating)
    return ratings


def fetch(client: httpx.Client, config: dict) -> dict[str, float]:
    leaderboard = config.get("leaderboard", "text")
    url = config.get("url", f"{DATASET_URL}/{leaderboard}/latest-00000-of-00001.parquet")
    response = client.get(url)
    response.raise_for_status()
    table = pq.read_table(
        io.BytesIO(response.content), columns=["model_name", "rating", "category"]
    )
    return parse(table.to_pylist(), config.get("category", "overall"))
