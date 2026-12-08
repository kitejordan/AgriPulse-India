"""Command line: `python -m agripulse <command>`."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from agripulse.client import AgmarknetClient, ApiError
from agripulse.config import ConfigError, Settings, load_dotenv
from agripulse.demo import write_demo_archive
from agripulse.pipeline import DailySync, import_csv
from agripulse.store import PartitionedCsvStore
from agripulse.transform import SchemaError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agripulse", description="Mandi price archive tools.")
    parser.add_argument("-v", "--verbose", action="store_true", help="show detailed progress")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="test the API key and show the feed's fields")
    sub.add_parser("fetch", help="download today's prices into the archive")
    sub.add_parser("stats", help="summarise what the archive holds")

    imp = sub.add_parser("import", help="load a historical CSV (e.g. a CEDA Agmarknet download)")
    imp.add_argument("file", type=Path)
    imp.add_argument("--since", type=date.fromisoformat, help="skip rows before this date (YYYY-MM-DD)")
    imp.add_argument("--commodities", help="comma-separated crops to keep, e.g. 'Wheat,Onion'")

    demo = sub.add_parser("demo", help="write synthetic demo data to a folder (for inspection only)")
    demo.add_argument(
        "--out", type=Path, required=True, help="folder to write into (never your real archive)"
    )
    demo.add_argument("--days", type=int, default=540)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(message)s")
    load_dotenv()
    settings = Settings.from_env()
    store = PartitionedCsvStore(settings.data_dir)

    try:
        if args.command == "check":
            return _check(settings)
        if args.command == "fetch":
            report = DailySync(AgmarknetClient(settings), store).run()
            print(report.summary())
            return 0
        if args.command == "import":
            commodities = args.commodities.split(",") if args.commodities else None
            report = import_csv(args.file, store, since=args.since, commodities=commodities)
            print(report.summary())
            return 0
        if args.command == "stats":
            return _stats(store)
        if args.command == "demo":
            rows = write_demo_archive(args.out, days=args.days)
            print(f"Wrote {rows:,} demo rows to {args.out}")
            return 0
    except (ConfigError, ApiError, SchemaError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


def _check(settings: Settings) -> int:
    info = AgmarknetClient(settings).probe()
    print("API key accepted.")
    print(f"Records currently available: {info['total_records']}")
    print(f"Fields: {', '.join(info['fields']) or '(none returned)'}")
    return 0


def _stats(store: PartitionedCsvStore) -> int:
    days = store.available_dates()
    if not days:
        print(f"Archive at {store.root} is empty. Run `python -m agripulse fetch` first.")
        return 0
    frame = store.read()
    print(f"Archive: {store.root}")
    print(f"Days: {len(days)} ({days[0]} to {days[-1]})")
    print(f"Rows: {len(frame):,}")
    print(f"Crops: {frame['Commodity'].nunique()}  Markets: {frame['Market'].nunique()}")
    return 0
