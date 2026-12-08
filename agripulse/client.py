"""HTTP client for the data.gov.in Agmarknet resource.

The pipeline only depends on the small `RecordSource` protocol, so a different
feed (another resource id, a scraper, a fixture) can be swapped in without
touching anything else.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any, Protocol

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from agripulse.config import Settings

log = logging.getLogger(__name__)

Record = dict[str, Any]


class ApiError(RuntimeError):
    """The remote API refused or could not answer. Messages never contain the API key."""


class RecordSource(Protocol):
    """Anything that can yield raw price records."""

    def fetch(self) -> Iterator[Record]: ...


class AgmarknetClient:
    """Pages through every record the API currently exposes."""

    def __init__(self, settings: Settings, session: requests.Session | None = None) -> None:
        self._settings = settings
        self._session = session or self._build_session(settings.max_retries)

    @staticmethod
    def _build_session(max_retries: int) -> requests.Session:
        retry = Retry(
            total=max_retries,
            backoff_factor=1.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
        )
        session = requests.Session()
        session.mount("https://", HTTPAdapter(max_retries=retry))
        session.headers["User-Agent"] = "AgriPulse/1.0 (+https://github.com)"
        return session

    def fetch(self) -> Iterator[Record]:
        """Yield every record, page by page, until the API runs dry."""
        settings = self._settings
        offset = 0
        for page in range(settings.max_pages):
            payload = self._get_page(offset=offset, limit=settings.page_size)
            records = payload.get("records") or []
            log.info("page %d: %d records (offset %d)", page + 1, len(records), offset)
            if not records:
                return
            yield from records
            offset += len(records)
            total = _to_int(payload.get("total"))
            if len(records) < settings.page_size or (total is not None and offset >= total):
                return
        log.warning("Stopped after max_pages=%d; more records may exist.", settings.max_pages)

    def probe(self) -> dict[str, Any]:
        """Fetch one record to check the key and report the feed's shape."""
        payload = self._get_page(offset=0, limit=1)
        records = payload.get("records") or []
        return {
            "total_records": _to_int(payload.get("total")),
            "fields": sorted(records[0]) if records else [],
            "sample": records[0] if records else None,
        }

    def _get_page(self, *, offset: int, limit: int) -> dict[str, Any]:
        params = {
            "api-key": self._settings.require_api_key(),
            "format": "json",
            "offset": offset,
            "limit": limit,
        }
        try:
            response = self._session.get(
                self._settings.endpoint, params=params, timeout=self._settings.timeout_seconds
            )
        except requests.RequestException as exc:
            # Do not chain: the original message embeds the full URL, key included.
            hint = ""
            if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
                hint = (
                    " data.gov.in is often unreachable from servers outside India "
                    "(for example GitHub Actions). Run the fetch from a computer on an Indian connection."
                )
            raise ApiError(f"Could not reach the API ({type(exc).__name__}).{hint}") from None

        if response.status_code in (401, 403):
            raise ApiError(f"The API rejected the key (HTTP {response.status_code}). Check DATA_GOV_API_KEY.")
        if response.status_code == 404:
            raise ApiError("The API resource was not found (HTTP 404). Check AGRIPULSE_RESOURCE_ID.")
        if not response.ok:
            raise ApiError(f"The API answered with HTTP {response.status_code}.")

        try:
            payload = response.json()
        except ValueError:
            raise ApiError("The API did not return JSON.") from None
        if not isinstance(payload, dict):
            raise ApiError("Unexpected API response shape.")
        if payload.get("error"):
            raise ApiError(f"The API reported an error: {payload['error']}")
        return payload


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
