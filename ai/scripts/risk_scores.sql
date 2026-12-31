-- What the risk model thinks of each account. Made in one go by train_risk.py, like a bank's nightly job.
CREATE TABLE IF NOT EXISTS risk_scores (
    account_id     text PRIMARY KEY,
    level          text NOT NULL CHECK (level IN ('high', 'medium', 'low')),
    ordinary_share real NOT NULL,  -- share of ordinary accounts that score at least this high
    guilty_share   real NOT NULL,  -- share of known laundering accounts that score at least this high
    reasons        jsonb NOT NULL
);
TRUNCATE risk_scores;
