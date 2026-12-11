# Bank Statement Reconciliation

A local Python and PostgreSQL pipeline for answering two questions about bank exports.

1. Does the imported ledger agree with the bank's statement for the same dates?
2. What was my monthly spending by category, after excluding internal movements and subtracting refunds?

The demo runs on invented transactions based on the shape of T-Bank exports. It covers a card repayment, a full refund, and a purchase after the credit statement cutoff. PostgreSQL stores the normalized ledger and performs the reconciliations and spending aggregation. The CLI outputs JSON with exact decimal amounts represented as strings.

[Credit-card mismatch case study](reconciliation-case-study.md)

## Run the demo

Requires Python 3.11+ and PostgreSQL. With Docker Compose, run these commands from this directory. You can also use an existing empty PostgreSQL database by setting its connection string in `DATABASE_URL`.

```sh
docker compose up -d --wait
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
export DATABASE_URL=postgresql://bank_demo:local-demo@127.0.0.1:55432/bank_demo
bank-reconcile load fixtures
bank-reconcile report 2026-11
bank-reconcile reconcile
```

The report shows **3,350 RUB** in net spending. The debit and credit statements both match. Running `load fixtures` a second time produces the same ledger and report. The integration tests also remove a purchase to show the resulting mismatch and verify that a failed batch rolls back atomically.

For the full-size demo, run `bank-reconcile load fixtures/demo` in place of `bank-reconcile load fixtures`. It includes 323 invented transactions across two accounts and produces **57,975 RUB** in November net spending. Both statements reconcile even though the export also contains a failed operation and a debit without a posting time. The expected report and statement totals are in `fixtures/demo/expected-results.json`.

```sh
TEST_DATABASE_URL="$DATABASE_URL" python -m unittest discover -s tests -v
```

## Input files

| File | Purpose |
| --- | --- |
| `accounts_light_ib.json` | Account IDs, types, and currencies. |
| `operations*.json` | Transaction files, including any dates needed to cover the statement period. Each row is keyed by account and operation row ID. |
| `statements*.json` | Optional statement summaries with account, ID, inclusive period, opening and closing balances, and total credits and debits. Use the supplied debit fixture as a template for statement totals from a debit PDF or bank export. |

Use a separate local database for private imports and pass the path to your export directory. The repo contains only synthetic data. Keep private reports, statements, and bank credentials outside it. Fetching live bank data and parsing PDFs are outside this version.

## What the checks mean

- **Reconciliation** compares posted debits and credits in the statement window, then checks the closing balance implied by the imported ledger. It reports differences in both directions and also checks whether the statement's own totals satisfy the same balance equation. Exit status 1 means a discrepancy or no statements. Exit status 2 means an input or database error.
- **Spending** uses the posted date in Europe/Moscow and the amount in the account currency. It counts purchase debits and subtracts refund credits, keeps currencies separate, and lists counts of excluded or unclassified activity. An internal movement or card repayment flagged by the source stays in the ledger for reconciliation.
- **Assumptions** include gross statement inflows and outflows, stable row IDs within an account, and a bank-provided posting timestamp. Rows without a posting time are surfaced in the spending report and excluded from statement comparisons. Transactions with ambiguous labels remain unclassified. A reported difference can come from missing activity or mismatched bank definitions. The pipeline does not infer a missing transaction from a balance difference.
