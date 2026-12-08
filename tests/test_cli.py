"""Run the real CLI against a tiny local HTTP server that mimics the API."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from agripulse import schema
from agripulse.cli import main
from agripulse.store import PartitionedCsvStore

RECORDS = [
    {
        "state": "Punjab",
        "district": "Ludhiana",
        "market": "Khanna",
        "commodity": "Wheat",
        "variety": "Dara",
        "grade": "FAQ",
        "arrival_date": f"0{day}/12/2026",
        "min_price": "2300",
        "max_price": "2600",
        "modal_price": "2450",
    }
    for day in (7, 8)
] + [
    {
        "state": "Bihar",
        "district": "Gaya",
        "market": "Gaya",
        "commodity": "Rice",
        "variety": "Common",
        "grade": "FAQ",
        "arrival_date": "08/12/2026",
        "min_price": "3000",
        "max_price": "3300",
        "modal_price": "3100",
    },
]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if query.get("api-key") != ["good-key"]:
            self.send_response(403)
            self.end_headers()
            return
        offset, limit = int(query["offset"][0]), int(query["limit"][0])
        body = json.dumps({"total": len(RECORDS), "records": RECORDS[offset : offset + limit]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def api(monkeypatch, tmp_path):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AGRIPULSE_BASE_URL", f"http://127.0.0.1:{server.server_port}/resource")
    monkeypatch.setenv("AGRIPULSE_DATA_DIR", str(tmp_path / "prices"))
    monkeypatch.setenv("AGRIPULSE_PAGE_SIZE", "2")  # forces several pages
    monkeypatch.setattr("agripulse.cli.load_dotenv", lambda: None)
    yield tmp_path / "prices"
    server.shutdown()


def test_fetch_downloads_every_page_into_daily_files(api, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "good-key")
    assert main(["fetch"]) == 0
    assert "new_rows=3" in capsys.readouterr().out
    store = PartitionedCsvStore(api)
    assert len(store.available_dates()) == 2
    assert set(store.read()[schema.COMMODITY].astype(str)) == {"Wheat", "Rice"}
    # a second run adds nothing
    assert main(["fetch"]) == 0
    assert "new_rows=0" in capsys.readouterr().out


def test_check_reports_the_feed_shape(api, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "good-key")
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert "API key accepted" in out and "arrival_date" in out and "3" in out


def test_wrong_key_exits_nonzero_without_echoing_it(api, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "bad-key")
    assert main(["fetch"]) == 1
    err = capsys.readouterr().err
    assert "rejected the key" in err and "bad-key" not in err


def test_missing_key_exits_nonzero_with_instructions(api, monkeypatch, capsys):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    assert main(["fetch"]) == 1
    assert "DATA_GOV_API_KEY is not set" in capsys.readouterr().err


def test_stats_on_an_archive(api, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "good-key")
    main(["fetch"])
    capsys.readouterr()
    assert main(["stats"]) == 0
    out = capsys.readouterr().out
    assert "Days: 2" in out and "Rows: 3" in out
