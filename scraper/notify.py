"""Hittar nyligen släppta modeller som inte setts förut och skriver en notis om dem."""

from datetime import datetime, timedelta
from pathlib import Path

from scraper.models import TrackedModel

DEFAULT_MAX_AGE_DAYS = 7


def find_new(
    models: list[TrackedModel], seen: set[str], now: datetime, max_age_days: int
) -> list[TrackedModel]:
    """Osedda modeller med färskt släppdatum.

    Åldersgränsen gör att en ny leverantör i config inte ger notiser om gamla modeller.
    """
    oldest = now - timedelta(days=max_age_days)
    return [m for m in models if m.id not in seen and m.created and m.created >= oldest]


def _price(value: float | None) -> str:
    return "okänt" if value is None else f"${value:g}"


def render(models: list[TrackedModel]) -> str:
    """Första raden är ärendets rubrik, resten är texten i Markdown."""
    names = ", ".join(m.name for m in models[:3])
    more = f" och {len(models) - 3} till" if len(models) > 3 else ""
    label = "Ny modell" if len(models) == 1 else f"{len(models)} nya modeller"
    lines = [f"{label}: {names}{more}", ""]
    for m in models:
        lines.append(
            f"- [{m.name}]({m.url}) från {m.provider_name}, släppt {m.created:%Y-%m-%d}. "
            f"Pris per miljon tokens: {_price(m.price_in)} in, {_price(m.price_out)} ut."
        )
    return "\n".join(lines) + "\n"


def write(path: Path, models: list[TrackedModel]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(models), encoding="utf-8")
