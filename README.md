# Bank Statement Reconciliation

A local Python and PostgreSQL CLI that reconciles T-Bank JSON exports against statement totals and reports net spending by category. It keeps both sides of a card repayment in the ledger and excludes them from spending.

![November 2026 synthetic example. Purchases of 58,715 RUB less 740 RUB in refunds give 57,975 RUB in net spending. Both statements match.](docs/november-2026.svg)

In the [full demo](fixtures/demo), groceries and dining account for **37,820 RUB (65.2%)** of net spending. The report counts 239 purchases and subtracts two refunds. It flags a failed payment and a debit with no posting time, and excludes both from spending.

The credit card statement closes on 21 November. The 780 RUB purchase posted on 25 November belongs in the monthly report but falls outside that statement. [See how to investigate a balance mismatch](reconciliation-case-study.md).

<details>
<summary>Check the numbers against the 323 synthetic transactions</summary>

The export starts on 22 October to cover the full credit card statement. Of the 323 rows, 249 fall in November. The spending report uses the calendar month. Reconciliation checks each account against its own statement window.

| Category | Net spending (RUB) | Share |
| --- | ---: | ---: |
| Groceries | 24,940 | 43.0% |
| Dining | 12,880 | 22.2% |
| Household | 9,465 | 16.3% |
| Transport | 9,175 | 15.8% |
| Subscriptions | 1,515 | 2.6% |
| **Total** | **57,975** | **100%** |

Shares are rounded to one decimal place.

| Statement | Opening (RUB) | Credits | Debits | Computed close | Statement close |
| --- | ---: | ---: | ---: | ---: | ---: |
| Debit · 1–30 Nov | 37,950 | 52,090 | 58,665 | 31,375 | 31,375 |
| Credit · 22 Oct – 21 Nov | −3,000 | 3,150 | 3,705 | −3,555 | −3,555 |

[Expected results](fixtures/demo/expected-results.json) · [SQL queries](bank_reconciliation/store.py) · [Integration tests](tests/test_pipeline.py)

</details>

## Run the demo

Requires Python 3.11+ and PostgreSQL. Start with an empty demo database. With Docker Compose, run these commands from this directory. You can also use an existing empty PostgreSQL database by setting its connection string in `DATABASE_URL`.

```sh
docker compose up -d --wait
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
export DATABASE_URL=postgresql://bank_demo:local-demo@127.0.0.1:55432/bank_demo
bank-reconcile load fixtures/demo
bank-reconcile report 2026-11
bank-reconcile reconcile
```

The full demo returns **57,975 RUB** in net spending. Both statements reconcile. The CLI writes monetary values as decimal strings in JSON. Repeating the import leaves the ledger and the report unchanged.

For the smaller **3,350 RUB** example, start with a fresh database and run `bank-reconcile load fixtures` instead. The importer updates rows by ID and keeps other rows already present.

## Run the integration tests

The tests remove a purchase to expose a 1,400 RUB discrepancy and verify that a failed batch rolls back atomically. Each test creates and drops its own schema in the demo database.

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
