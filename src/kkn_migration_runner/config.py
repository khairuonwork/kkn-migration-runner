from __future__ import annotations

import os
from pathlib import Path

from .models import RunnerError


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key in {"SOURCE_DATABASE_URL", "TARGET_DATABASE_URL"}:
            os.environ.setdefault(key, value)


def connection_urls() -> tuple[str, str]:
    source_url = os.environ.get("SOURCE_DATABASE_URL")
    target_url = os.environ.get("TARGET_DATABASE_URL")

    if not source_url or not target_url:
        raise RunnerError(
            "validate_config",
            "SOURCE_DATABASE_URL atau TARGET_DATABASE_URL belum diatur",
        )

    return source_url, target_url

