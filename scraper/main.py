import argparse
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml

from scraper import store
from scraper.models import SourceStatus
from scraper.sources import openrouter

log = logging.getLogger("scraper")

USER_AGENT = "Mozilla/5.0 (compatible; llm-tracker/0.1)"


def error_text(exc: Exception) -> str:
    return str(exc).splitlines()[0] if str(exc) else type(exc).__name__


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def make_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=30,
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=2),
    )


def run(
    data_dir: Path,
    config_dir: Path,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
    client: httpx.Client | None = None,
) -> int:
    now = now or datetime.now(UTC).replace(microsecond=0)
    config = load_yaml(config_dir / "sources.yaml").get("openrouter") or {}

    previous = store.load(data_dir / "meta.json").get("sources", {}).get("openrouter")
    last_success = SourceStatus.model_validate(previous).last_success if previous else None

    own_client = client is None
    client = client or make_client()
    try:
        models = openrouter.fetch(client, config, now)
        if not models:
            raise RuntimeError("tomt svar")
        status = SourceStatus(ok=True, count=len(models), checked_at=now, last_success=now)
        log.info("OpenRouter: %d modeller", len(models))
    except Exception as exc:  # noqa: BLE001
        # Behåll föregående models.json så att sidan fortsätter visa senaste lyckade data
        models = None
        status = SourceStatus(
            ok=False, error=error_text(exc), checked_at=now, last_success=last_success
        )
        log.error("OpenRouter misslyckades: %s", status.error)
    finally:
        if own_client:
            client.close()

    if dry_run:
        log.info("Torrkörning: inget sparades.")
    else:
        if models is not None:
            store.save(data_dir / "models.json", now, "models", models)
        store.save(data_dir / "meta.json", now, "sources", {"openrouter": status})

    return 0 if status.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scraper", description="LLM-tracker: hämta modeller")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--dry-run", action="store_true", help="spara inget")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return run(args.data_dir, args.config_dir, dry_run=args.dry_run)
