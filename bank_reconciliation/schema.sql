CREATE TABLE IF NOT EXISTS accounts (
    id text PRIMARY KEY,
    account_type text NOT NULL,
    currency text NOT NULL
);

CREATE TABLE IF NOT EXISTS operations (
    account_id text REFERENCES accounts(id),
    id text,
    occurred_at timestamptz NOT NULL,
    posted_at timestamptz,
    amount numeric NOT NULL CHECK (amount >= 0),
    currency text NOT NULL,
    direction text NOT NULL CHECK (direction IN ('Debit', 'Credit')),
    status text NOT NULL,
    operation_group text,
    internal boolean NOT NULL,
    category text,
    is_refund boolean NOT NULL,
    PRIMARY KEY (account_id, id)
);

CREATE TABLE IF NOT EXISTS statements (
    account_id text REFERENCES accounts(id),
    id text,
    starts_at timestamptz NOT NULL,
    ends_before timestamptz NOT NULL CHECK (ends_before > starts_at),
    currency text NOT NULL,
    opening_balance numeric NOT NULL,
    closing_balance numeric NOT NULL,
    credits numeric NOT NULL CHECK (credits >= 0),
    debits numeric NOT NULL CHECK (debits >= 0),
    PRIMARY KEY (account_id, id)
);

CREATE INDEX IF NOT EXISTS operations_posted_idx
    ON operations (account_id, posted_at)
    WHERE status = 'OK';
