import pytest
import requests

from agripulse.client import AgmarknetClient, ApiError
from agripulse.config import ConfigError, Settings

KEY = "SECRET-KEY-123"


class FakeResponse:
    def __init__(self, payload=None, status=200, json_error=False):
        self._payload, self.status_code, self._json_error = payload, status, json_error

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(dict(params))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client(*responses, page_size=2):
    session = FakeSession(*responses)
    return AgmarknetClient(Settings(api_key=KEY, page_size=page_size), session), session


def test_pages_until_a_short_page():
    c, session = client(
        FakeResponse({"total": 5, "records": [{"a": 1}, {"a": 2}]}),
        FakeResponse({"total": 5, "records": [{"a": 3}, {"a": 4}]}),
        FakeResponse({"total": 5, "records": [{"a": 5}]}),
    )
    assert [r["a"] for r in c.fetch()] == [1, 2, 3, 4, 5]
    assert [call["offset"] for call in session.calls] == [0, 2, 4]


def test_stops_when_total_is_reached():
    c, session = client(FakeResponse({"total": 2, "records": [{"a": 1}, {"a": 2}]}))
    assert len(list(c.fetch())) == 2
    assert len(session.calls) == 1


def test_empty_feed_yields_nothing():
    c, _ = client(FakeResponse({"records": []}))
    assert list(c.fetch()) == []


def test_missing_key_is_a_config_error():
    c = AgmarknetClient(Settings(api_key=""), FakeSession())
    with pytest.raises(ConfigError):
        list(c.fetch())


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_key_gives_a_helpful_error_without_the_key(status):
    c, _ = client(FakeResponse(status=status))
    with pytest.raises(ApiError) as err:
        list(c.fetch())
    assert KEY not in str(err.value)
    assert "DATA_GOV_API_KEY" in str(err.value)


def test_error_payload_raises():
    c, _ = client(FakeResponse({"error": "Resource not available"}))
    with pytest.raises(ApiError, match="Resource not available"):
        list(c.fetch())


def test_non_json_raises():
    c, _ = client(FakeResponse(json_error=True))
    with pytest.raises(ApiError, match="JSON"):
        list(c.fetch())


def test_network_errors_never_leak_the_key():
    c, _ = client(requests.ConnectionError(f"failed for https://x?api-key={KEY}"))
    with pytest.raises(ApiError) as err:
        list(c.fetch())
    assert KEY not in str(err.value)
    assert err.value.__cause__ is None
    assert "outside India" in str(err.value)


def test_probe_reports_fields():
    c, _ = client(FakeResponse({"total": "99", "records": [{"state": "X", "market": "Y"}]}))
    info = c.probe()
    assert info["total_records"] == 99
    assert info["fields"] == ["market", "state"]
