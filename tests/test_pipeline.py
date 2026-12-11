from decimal import Decimal
import json
import os
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from bank_reconciliation.__main__ import monthly_report
from bank_reconciliation.imports import read_exports
from bank_reconciliation.store import RECONCILE, load


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Requires a PostgreSQL test database")
class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.connection = psycopg.connect(
            os.environ["TEST_DATABASE_URL"], autocommit=True, row_factory=dict_row
        )
        self.addCleanup(self.connection.close)
        schema = sql.Identifier(f"test_bank_{uuid4().hex}")
        self.connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        self.addCleanup(
            self.connection.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(schema)
        )
        self.connection.execute(sql.SQL("SET search_path TO {}").format(schema))
        self.exports = read_exports(FIXTURES)
        load(self.connection, self.exports)

    def test_replay_report_and_reconciliation(self):
        original = monthly_report(self.connection, "2026-11")["currencies"]["RUB"]
        load(self.connection, self.exports)
        self.assertEqual(monthly_report(self.connection, "2026-11")["currencies"]["RUB"], original)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) AS n FROM operations").fetchone()["n"], 11)
        expected = json.loads((FIXTURES / "expected-results.json").read_text())
        self.assertEqual(original["net_spending"], Decimal(expected["november_net_spending_rub"]))
        self.assertEqual(original["categories"], expected["by_category_rub"])
        self.assertEqual(original["excluded_counts"]["internal"], 2)
        statements = self.connection.execute(RECONCILE).fetchall()
        self.assertEqual(len(statements), 2)
        self.assertTrue(all(row["matches"] for row in statements))

    def test_statement_mismatch_exposes_difference(self):
        self.connection.execute(
            "DELETE FROM operations WHERE id = 'demo-row-4' AND account_id = 'demo-credit'"
        )
        row = next(r for r in self.connection.execute(RECONCILE) if r["account_id"] == "demo-credit")
        self.assertFalse(row["matches"])
        self.assertEqual(row["debit_difference"], Decimal(-1400))

    def test_full_size_demo_matches_expected_results(self):
        demo = FIXTURES / "demo"
        exports = read_exports(demo)
        load(self.connection, exports)
        expected = json.loads((demo / "expected-results.json").read_text())
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) AS n FROM operations").fetchone()["n"],
            expected["operation_rows"],
        )
        report = monthly_report(self.connection, "2026-11")["currencies"]["RUB"]
        self.assertEqual(report["net_spending"], expected["november_net_spending_rub"])
        self.assertEqual(report["categories"], expected["by_category_rub"])
        self.assertEqual(report["excluded_counts"]["missing_posting_time"], 1)
        self.assertEqual(report["excluded_counts"]["other_status"], 1)
        statements = self.connection.execute(RECONCILE).fetchall()
        self.assertEqual(len(statements), 2)
        self.assertTrue(all(row["matches"] for row in statements))

    def test_failed_import_rolls_back(self):
        accounts, operations, statements = self.exports
        invalid = ("nonexistent-account", *operations[0][1:])
        additional_account = ("new-account", "Current", "RUB")
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            load(self.connection, ([*accounts, additional_account], [*operations, invalid], statements))
        self.assertEqual(self.connection.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()["n"], 2)
