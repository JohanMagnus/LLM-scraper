import argparse
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml

from scraper import notify, store
from scraper.models import SourceStatus, TrackedModel
from scraper.sources import lmarena, openrouter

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


def update_seen(
    path: Path,
    models: list[TrackedModel],
    config: dict,
    now: datetime,
    notify_file: Path | None,
) -> None:
    """Minns alla sedda modeller och skriver en notis om de nya.

    Första körningen, när seen.json saknas, fyller bara listan.
    """
    first_run = not path.exists()
    seen = set(store.load(path).get("ids", []))
    max_age_days = config.get("max_age_days", notify.DEFAULT_MAX_AGE_DAYS)
    new = [] if first_run else notify.find_new(models, seen, now, max_age_days)
    if new:
        log.info("Nya modeller: %s", ", ".join(m.id for m in new))
        if notify_file:
            notify.write(notify_file, new)
    ids = seen | {m.id for m in models}
    if first_run or ids != seen:
        store.save(path, now, "ids", sorted(ids))


def run(
    data_dir: Path,
    config_dir: Path,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
    client: httpx.Client | None = None,
    notify_file: Path | None = None,
) -> int:
    now = now or datetime.now(UTC).replace(microsecond=0)
    config = load_yaml(config_dir / "sources.yaml")
    previous_status = store.load(data_dir / "meta.json").get("sources", {})
    statuses: dict[str, SourceStatus] = {}

    def attempt[T](name: str, fetch: Callable[[], T]) -> T | None:
        previous = previous_status.get(name)
        last_success = SourceStatus.model_validate(previous).last_success if previous else None
        try:
            result = fetch()
            if not result:
                raise RuntimeError("tomt svar")
        except Exception as exc:  # noqa: BLE001
            statuses[name] = SourceStatus(
                ok=False, error=error_text(exc), checked_at=now, last_success=last_success
            )
            log.error("%s misslyckades: %s", name, statuses[name].error)
            return None
        statuses[name] = SourceStatus(ok=True, count=len(result), checked_at=now, last_success=now)
        log.info("%s: %d poster", name, len(result))
        return result

    own_client = client is None
    client = client or make_client()
    try:
        models = attempt(
            "openrouter", lambda: openrouter.fetch(client, config.get("openrouter") or {}, now)
        )
        ratings = attempt("lmarena", lambda: lmarena.fetch(client, config.get("lmarena") or {}))
    finally:
        if own_client:
            client.close()

    # Misslyckas OpenRouter behålls föregående models.json så att sidan visar senaste lyckade data
    if models is not None:
        if ratings is None:
            # Betygen ändras sällan: återanvänd föregående körnings betyg hellre än att tappa dem
            previous_models = store.load(data_dir / "models.json").get("models", [])
            old = {m["id"]: m.get("rating") for m in previous_models}
            models = [m.model_copy(update={"rating": old.get(m.id)}) for m in models]
        else:
            aliases = (config.get("lmarena") or {}).get("aliases") or {}
            models = [
                m.model_copy(
                    update={"rating": ratings.get(lmarena.name_key(aliases.get(m.id, m.name)))}
                )
                for m in models
            ]
        log.info(
            "%d av %d modeller har betyg", sum(m.rating is not None for m in models), len(models)
        )

    if dry_run:
        log.info("Torrkörning: inget sparades.")
    else:
        if models is not None:
            store.save(data_dir / "models.json", now, "models", models)
            update_seen(
                data_dir / "seen.json", models, config.get("notify") or {}, now, notify_file
            )
        store.save(data_dir / "meta.json", now, "sources", statuses)

    return 0 if statuses["openrouter"].ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scraper", description="LLM-tracker: hämta modeller")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--notify-file", type=Path, help="skriv notis om nya modeller hit")
    parser.add_argument("--dry-run", action="store_true", help="spara inget")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return run(args.data_dir, args.config_dir, dry_run=args.dry_run, notify_file=args.notify_file)
