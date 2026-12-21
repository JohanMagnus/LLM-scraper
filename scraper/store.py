import json
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, generated_at: datetime, key: str, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": generated_at, key: value}
    text = TypeAdapter(dict).dump_json(payload, indent=1).decode("utf-8")
    path.write_text(text + "\n", encoding="utf-8")
