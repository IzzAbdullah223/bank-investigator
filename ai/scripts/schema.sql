-- Rebuilds this project's own tables from scratch.
DROP TABLE IF EXISTS decisions, investigations, alerts, payments, accounts;

CREATE TABLE accounts (
    id         text PRIMARY KEY,
    bank_name  text,
    owner_id   text,
    owner_name text,
    complete   boolean NOT NULL  -- true: we loaded every payment of this account
);

CREATE TABLE payments (
    id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    paid_at      timestamp NOT NULL,
    from_account text NOT NULL REFERENCES accounts (id),
    to_account   text NOT NULL REFERENCES accounts (id),
    amount       numeric(18, 2) NOT NULL,
    currency     text NOT NULL,
    usd          numeric(18, 2) NOT NULL
);
CREATE INDEX payments_from ON payments (from_account, paid_at);
CREATE INDEX payments_to ON payments (to_account, paid_at);
CREATE INDEX accounts_owner ON accounts (owner_id);

CREATE TABLE alerts (
    id         integer PRIMARY KEY,
    account_id text NOT NULL REFERENCES accounts (id),
    reason     text NOT NULL,
    demo       boolean NOT NULL DEFAULT false  -- shown in the app; the final test cases stay hidden
);
