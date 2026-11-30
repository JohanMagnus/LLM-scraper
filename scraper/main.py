import argparse
import json
import logging
import os
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import yaml

from scraper import alerts as alert_engine
from scraper import notify, store
from scraper.models import Alert, HFModel, Post, PriceChange, SourceStatus, TrackedModel
from scraper.sources import blogs, huggingface, openrouter

log = logging.getLogger("scraper")

USER_AGENT = "Mozilla/5.0 (compatible; llm-tracker/0.1)"
EMAIL_RETRY_WINDOW = timedelta(hours=48)
SOURCES = ("openrouter", "huggingface", "blogs")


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


def send_pending(
    all_alerts: list[Alert],
    email_config: dict,
    env: Mapping[str, str],
    now: datetime,
    dry_run: bool,
) -> None:
    pending = [
        a for a in all_alerts if not a.emailed and now - a.triggered_at <= EMAIL_RETRY_WINDOW
    ]
    if not pending or email_config.get("enabled", True) is False:
        return
    settings = notify.SmtpSettings.from_env(env)
    if dry_run:
        sender = settings.sender if settings else "avsandare@example.com"
        recipients = settings.recipients if settings else ["mottagare@example.com"]
    elif settings is None:
        log.info("E-post inte konfigurerad (SMTP_HOST/ALERT_EMAIL_TO saknas), hoppar över.")
        return
    else:
        sender, recipients = settings.sender, settings.recipients
    message = notify.build_message(
        pending,
        sender,
        recipients,
        email_config.get("subject_prefix", "[LLM-tracker]"),
        env.get("DASHBOARD_URL", ""),
    )
    if dry_run:
        print(f"--- Torrkörning: e-post som skulle skickas ---\nÄmne: {message['Subject']}")
        print(message.get_body(preferencelist=("plain",)).get_content())
        return
    try:
        notify.send(message, settings)
    except Exception as exc:  # noqa: BLE001
        log.error("Kunde inte skicka e-post, försöker igen nästa körning: %s", exc)
        return
    for alert in pending:
        alert.emailed = True
    log.info("Skickade %d larm till %s", len(pending), ", ".join(recipients))


def run(
    data_dir: Path,
    config_dir: Path,
    *,
    dry_run: bool = False,
    send_email: bool = True,
    only: list[str] | None = None,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
    client: httpx.Client | None = None,
) -> int:
    env = os.environ if env is None else env
    now = now or datetime.now(UTC).replace(microsecond=0)
    sources_config = load_yaml(config_dir / "sources.yaml")
    alerts_config = load_yaml(config_dir / "alerts.yaml")

    def enabled(name: str) -> bool:
        if only and name not in only:
            return False
        return (sources_config.get(name) or {}).get("enabled", True) is not False

    meta_path = data_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    previous_status = {
        name: SourceStatus.model_validate(status)
        for name, status in meta.get("sources", {}).items()
    }
    statuses: dict[str, SourceStatus] = dict(previous_status)

    def record(name: str, count: int = 0, error: str | None = None) -> None:
        previous = previous_status.get(name)
        statuses[name] = SourceStatus(
            ok=error is None,
            count=count,
            error=error,
            checked_at=now,
            last_success=now if error is None else (previous.last_success if previous else None),
        )
        if error:
            log.error("Källan %s misslyckades: %s", name, error)
        else:
            log.info("Källan %s: %d poster", name, count)

    models = store.load_list(data_dir / "models.json", "models", TrackedModel)
    history = store.load_price_history(data_dir / "price_history.json")
    hf_models = store.load_list(data_dir / "huggingface.json", "models", HFModel)
    posts = store.load_list(data_dir / "posts.json", "posts", Post)
    all_alerts = store.load_list(data_dir / "alerts.json", "alerts", Alert)

    new_models: list[TrackedModel] = []
    price_changes: list[PriceChange] = []
    new_posts: list[Post] = []
    attempted = 0

    own_client = client is None
    client = client or make_client()
    try:
        if enabled("openrouter"):
            attempted += 1
            try:
                fetched = openrouter.fetch(client, sources_config.get("openrouter") or {}, now)
                if not fetched:
                    raise RuntimeError("tomt svar")
                models, new_models, price_changes = store.merge_models(models, fetched)
                history = store.update_price_history(history, fetched, now)
                record("openrouter", len(fetched))
            except Exception as exc:  # noqa: BLE001
                record("openrouter", error=error_text(exc))

        if enabled("huggingface"):
            attempted += 1
            try:
                fetched_hf = huggingface.fetch(client, sources_config.get("huggingface") or {}, now)
                if not fetched_hf:
                    raise RuntimeError("tomt svar")
                hf_models = store.merge_hf(hf_models, fetched_hf)
                record("huggingface", len(fetched_hf))
            except Exception as exc:  # noqa: BLE001
                record(
                    "huggingface",
                    error=error_text(exc),
                )

        if enabled("blogs"):
            attempted += 1
            fetched_posts, errors = blogs.fetch(client, sources_config.get("blogs") or {}, now)
            posts, new_posts = store.merge_posts(posts, fetched_posts, now)
            error = "; ".join(f"{k}: {v}" for k, v in errors.items()) or None
            if not fetched_posts and not error:
                error = "inga bloggar konfigurerade"
            record("blogs", len(fetched_posts), error)
    finally:
        if own_client:
            client.close()

    candidates = alert_engine.evaluate(
        alerts_config.get("rules") or [],
        new_models=new_models,
        price_changes=price_changes,
        new_posts=new_posts,
        hf_models=hf_models,
        now=now,
    )
    before = {a.id for a in all_alerts}
    first_run = not (data_dir / "alerts.json").exists()
    all_alerts = alert_engine.merge(all_alerts, candidates, now)
    new_alerts = [a for a in all_alerts if a.id not in before]
    if first_run:
        # Första körningen: visa i dashboarden men mejla inte allt som redan finns
        for alert in new_alerts:
            alert.emailed = True
    log.info(
        "%d nya modeller, %d prisändringar, %d nya inlägg, %d nya larm",
        len(new_models),
        len(price_changes),
        len(new_posts),
        len(new_alerts),
    )
    for alert in new_alerts:
        log.info("LARM [%s] %s", alert.rule, alert.title)

    if send_email:
        send_pending(all_alerts, alerts_config.get("email") or {}, env, now, dry_run)

    if dry_run:
        log.info("Torrkörning: inget sparades.")
    else:
        store.save(data_dir / "models.json", now, "models", models)
        store.save(data_dir / "price_history.json", now, "history", history)
        store.save(data_dir / "huggingface.json", now, "models", hf_models)
        store.save(data_dir / "posts.json", now, "posts", posts)
        store.save(data_dir / "alerts.json", now, "alerts", all_alerts)
        store.save(data_dir / "meta.json", now, "sources", statuses)

    failed = [n for n in SOURCES if enabled(n) and not statuses[n].ok]
    # Blogg-fel är ofta delvisa; körningen räknas som misslyckad först när allt föll
    return 1 if attempted and len(failed) == attempted else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scraper", description="LLM-tracker: skrapa och larma")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--dry-run", action="store_true", help="spara inget, skicka inget")
    parser.add_argument("--no-email", action="store_true", help="skicka inga e-postlarm")
    parser.add_argument("--only", action="append", choices=SOURCES, help="kör bara vald källa")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return run(
        args.data_dir,
        args.config_dir,
        dry_run=args.dry_run,
        send_email=not args.no_email,
        only=args.only,
    )
