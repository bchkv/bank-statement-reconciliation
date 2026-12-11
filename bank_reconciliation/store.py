"""PostgreSQL writes and queries for the local bank ledger."""

from importlib.resources import files
from psycopg import sql


ACCOUNT_FIELDS = ("id", "account_type", "currency")
OPERATION_FIELDS = (
    "account_id", "id", "occurred_at", "posted_at", "amount", "currency", "direction",
    "status", "operation_group", "internal", "category", "is_refund",
)
STATEMENT_FIELDS = (
    "account_id", "id", "starts_at", "ends_before", "currency", "opening_balance",
    "closing_balance", "credits", "debits",
)


def upsert(cursor, table, columns, key_columns, rows):
    fields = sql.SQL(", ").join(map(sql.Identifier, columns))
    keys = sql.SQL(", ").join(map(sql.Identifier, key_columns))
    update_fields = [sql.Identifier(column) for column in columns if column not in key_columns]
    updates = sql.SQL(", ").join(
        sql.SQL("{} = EXCLUDED.{}").format(field, field) for field in update_fields
    )
    query = sql.SQL(
        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}"
    ).format(
        sql.Identifier(table), fields, sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        keys, updates,
    )
    cursor.executemany(query, rows)


def load(connection, exports):
    accounts, operations, statements = exports
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('bank-statement-reconciliation'))")
        cursor.execute(files(__package__).joinpath("schema.sql").read_text(encoding="utf-8"))
        upsert(cursor, "accounts", ACCOUNT_FIELDS, ("id",), accounts)
        upsert(cursor, "operations", OPERATION_FIELDS, ("account_id", "id"), operations)
        upsert(cursor, "statements", STATEMENT_FIELDS, ("account_id", "id"), statements)
    return {"account_rows": len(accounts), "operation_rows": len(operations), "statement_rows": len(statements)}


REPORT = """
WITH monthly AS (
    SELECT *,
        CASE
            WHEN status <> 'OK' THEN 'other_status'
            WHEN posted_at IS NULL THEN 'missing_posting_time'
            WHEN internal THEN 'internal'
            WHEN direction = 'Credit' AND is_refund THEN 'refund'
            WHEN direction = 'Debit' AND operation_group = 'PAY' THEN 'purchase'
            WHEN operation_group = 'TRANSFER' THEN 'transfer'
            WHEN operation_group = 'INCOME' THEN 'income'
            ELSE 'unclassified'
        END AS classification
    FROM operations
    WHERE COALESCE(posted_at, occurred_at) >= %(start)s
      AND COALESCE(posted_at, occurred_at) < %(end)s
)
SELECT currency, classification,
       CASE WHEN classification IN ('purchase', 'refund')
            THEN COALESCE(category, 'Uncategorized') END AS category,
       COUNT(*) AS count,
       SUM(CASE WHEN direction = 'Debit' THEN amount ELSE -amount END) AS net_outflow
FROM monthly
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
"""


RECONCILE = """
WITH compared AS (
    SELECT s.*,
        COALESCE(SUM(o.amount) FILTER (WHERE o.direction = 'Credit' AND o.currency = s.currency), 0)
            AS imported_credits,
        COALESCE(SUM(o.amount) FILTER (WHERE o.direction = 'Debit' AND o.currency = s.currency), 0)
            AS imported_debits,
        COUNT(*) FILTER (WHERE o.currency <> s.currency) AS currency_mismatches
    FROM statements s
    LEFT JOIN operations o ON o.account_id = s.account_id
        AND o.status = 'OK' AND o.posted_at >= s.starts_at AND o.posted_at < s.ends_before
    GROUP BY s.account_id, s.id
)
SELECT account_id, id, starts_at, ends_before, currency,
       credits AS statement_credits, imported_credits,
       debits AS statement_debits, imported_debits,
       imported_credits - credits AS credit_difference,
       imported_debits - debits AS debit_difference,
       closing_balance AS statement_closing_balance,
       opening_balance + imported_credits - imported_debits AS computed_closing_balance,
       opening_balance + credits - debits - closing_balance AS statement_balance_difference,
       currency_mismatches,
       imported_credits = credits AND imported_debits = debits
           AND opening_balance + imported_credits - imported_debits = closing_balance
           AND currency_mismatches = 0 AS matches
FROM compared
ORDER BY starts_at, account_id, id
"""
