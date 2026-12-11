"""Normalize the selected fields from the T-Bank JSON exports."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def timestamp(data):
    return EPOCH + timedelta(milliseconds=data["milliseconds"])


def money(data):
    value = Decimal(str(data["value"]))
    if not value.is_finite():
        raise ValueError("Invalid money amount")
    return value, data["currency"]["strCode"]


def read_rows(path, normalize):
    rows = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    if not isinstance(rows, list):
        raise ValueError(f"{path.name} must contain a JSON array")
    for number, row in enumerate(rows, start=1):
        try:
            yield normalize(row)
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError) as error:
            raise ValueError(f"{path.name}, row {number}: invalid export fields") from error


def account(row):
    return row["id"], row["accountType"], row["currency"]["strCode"]


def operation(row):
    amount, currency = money(row["accountAmount"])
    posted_at = timestamp(row["debitingTime"]) if row.get("debitingTime") else None
    return (
        row["account"], row["id"], timestamp(row["operationTime"]), posted_at,
        amount, currency, row["type"], row["status"], row.get("group"),
        row["isInner"], (row.get("category") or {}).get("name"), bool(row.get("refund")),
    )


def statement(row):
    opening, currency = money(row["periodStartBalance"])
    closing, closing_currency = money(row["periodEndBalance"])
    credits, credit_currency = money(row["income"])
    debits, debit_currency = money(row["expense"])
    if {closing_currency, credit_currency, debit_currency} != {currency}:
        raise ValueError("Statement totals must use one currency")
    # Observed exports end at 23:59:59 or 23:59:59.999. Include that second.
    ends_before = timestamp(row["period"]["end"]).replace(microsecond=0) + timedelta(seconds=1)
    return (
        row["account"], row["id"], timestamp(row["period"]["start"]), ends_before,
        currency, opening, closing, abs(credits), abs(debits),
    )


def read_exports(directory: Path):
    operations = sorted(directory.glob("operations*.json"))
    if not operations:
        raise ValueError("No operations*.json files found")
    statements = sorted(directory.glob("statements*.json"))
    return (
        list(read_rows(directory / "accounts_light_ib.json", account)),
        [row for path in operations for row in read_rows(path, operation)],
        [row for path in statements for row in read_rows(path, statement)],
    )
