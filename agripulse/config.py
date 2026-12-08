"""Runtime settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
DEFAULT_BASE_URL = "https://api.data.gov.in/resource"


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Everything configurable about a run. Immutable; build with `from_env`."""

    api_key: str = field(default="", repr=False)  # never printed
    resource_id: str = DEFAULT_RESOURCE_ID
    base_url: str = DEFAULT_BASE_URL
    page_size: int = 1000
    timeout_seconds: float = 30.0
    max_retries: int = 4
    max_pages: int = 500
    data_dir: Path = PROJECT_ROOT / "data" / "prices"
    force_demo: bool = False

    @property
    def endpoint(self) -> str:
        return f"{self.base_url.rstrip('/')}/{self.resource_id}"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Build settings from `env` (defaults to the process environment)."""
        env = os.environ if env is None else env
        data_dir = Path(env.get("AGRIPULSE_DATA_DIR", "")) if env.get("AGRIPULSE_DATA_DIR") else None
        if data_dir is not None and not data_dir.is_absolute():
            data_dir = PROJECT_ROOT / data_dir
        return cls(
            api_key=env.get("DATA_GOV_API_KEY", "").strip(),
            resource_id=env.get("AGRIPULSE_RESOURCE_ID", DEFAULT_RESOURCE_ID).strip(),
            base_url=env.get("AGRIPULSE_BASE_URL", DEFAULT_BASE_URL).strip(),
            page_size=_positive_int(env, "AGRIPULSE_PAGE_SIZE", 1000),
            data_dir=data_dir or cls.data_dir,
            force_demo=env.get("AGRIPULSE_FORCE_DEMO", "").strip().lower() in {"1", "true", "yes"},
        )

    def require_api_key(self) -> str:
        if not self.api_key:
            raise ConfigError(
                "DATA_GOV_API_KEY is not set. Get a free key at data.gov.in "
                "(profile > My Account) and put it in your environment or a .env file."
            )
        return self.api_key


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a whole number, got {raw!r}.") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be positive, got {value}.")
    return value


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from `.env` into the environment without overriding it."""
    path = path or PROJECT_ROOT / ".env"
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))
