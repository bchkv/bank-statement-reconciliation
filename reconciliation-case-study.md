# Investigating a credit-card statement mismatch

The imported credits matched the bank's statement summary. The posted debit total was lower than the statement's expense total, and the ledger implied a different closing balance.

I checked the statement cutoff, the transaction dates, and the separately reported interest. One successful debit had an operation date on the final day of the statement and no posting timestamp. The pipeline excluded it from the posted ledger.

Two independent calculations reached the same closing balance:

- Opening balance + statement credits − statement expenses − statement interest
- Opening balance + imported credits − posted debits − the closing-day debit

The closing-day debit therefore equals the expense gap plus the separately reported interest. That identifies the row and the statement field that explain the numerical difference. The export lacks the posting timestamp and the statement summary lacks line items, so whether the bank combined interest with another charge in that row is still unverified.

The importer keeps its posted-only rule and reports the discrepancy. The itemized statement is the next source to check before assigning a posting date or splitting the debit. This write-up omits private amounts and transaction identifiers.
