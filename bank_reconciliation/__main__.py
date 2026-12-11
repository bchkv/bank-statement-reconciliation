import argparse
from datetime import date, datetime, time
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row

from .imports import read_exports
from .store import RECONCILE, REPORT, load


def month_bounds(month):
    start = date.fromisoformat(f"{month}-01")
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    zone = ZoneInfo("Europe/Moscow")
    return datetime.combine(start, time.min, zone), datetime.combine(end, time.min, zone)


def monthly_report(connection, month):
    start, end = month_bounds(month)
    rows = connection.execute(REPORT, {"start": start, "end": end}).fetchall()
    currencies = {}
    for row in rows:
        result = currencies.setdefault(
            row["currency"], {"net_spending": Decimal(0), "categories": {}, "excluded_counts": {}}
        )
        if row["category"] is None:
            result["excluded_counts"][row["classification"]] = row["count"]
        else:
            amount = row["net_outflow"]
            prior = result["categories"].get(row["category"], Decimal(0))
            result["categories"][row["category"]] = prior + amount
            result["net_spending"] += amount
    return {"month": month, "currencies": currencies}


def main():
    parser = argparse.ArgumentParser(description="Reconcile bank exports and report monthly spending.")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("load", help="Load accounts, operations, and statement JSON files")
    ingest.add_argument("directory", type=Path)
    report = commands.add_parser("report", help="Report posted spending by category and currency")
    report.add_argument("month", metavar="YYYY-MM")
    commands.add_parser("reconcile", help="Compare posted ledger activity with statement totals")
    args = parser.parse_args()
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL to a PostgreSQL connection string")

    try:
        exports = read_exports(args.directory) if args.command == "load" else None
        with psycopg.connect(dsn, row_factory=dict_row) as connection:
            if args.command == "load":
                result = load(connection, exports)
            elif args.command == "report":
                result = monthly_report(connection, args.month)
            else:
                result = connection.execute(RECONCILE).fetchall()
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        if args.command == "reconcile" and (not result or any(not row["matches"] for row in result)):
            return 1
        return 0
    except (OSError, ValueError, psycopg.Error) as error:
        # Database details can include identifiers or ledger rows.
        detail = type(error).__name__ if isinstance(error, psycopg.Error) else str(error)
        print(f"bank-reconcile: {detail}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
