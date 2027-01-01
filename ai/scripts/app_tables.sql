-- What the app saves. Decisions are only ever added, never changed: together they are the audit log.
CREATE TABLE IF NOT EXISTS investigations (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id   integer NOT NULL REFERENCES alerts (id),
    status     text NOT NULL CHECK (status IN ('running', 'done', 'failed')),
    live       boolean NOT NULL DEFAULT true,  -- false: loaded from an earlier test run
    model      text NOT NULL,
    events     jsonb NOT NULL DEFAULT '[]',
    report     jsonb,
    unproven   integer NOT NULL DEFAULT 0,
    cost_usd   numeric(10, 5) NOT NULL DEFAULT 0,
    seconds    real NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS investigations_alert ON investigations (alert_id, id DESC);

CREATE TABLE IF NOT EXISTS decisions (
    id               integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id         integer NOT NULL REFERENCES alerts (id),
    investigation_id integer NOT NULL REFERENCES investigations (id),
    decision         text NOT NULL CHECK (decision IN ('close', 'ask_for_info', 'escalate')),
    note             text NOT NULL DEFAULT '',
    ticket_url       text,  -- the case ticket on GitHub, after an escalation
    visitor          uuid NOT NULL,  -- a random id from the browser's cookie: everybody sees only their own decisions
    created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS decisions_visitor ON decisions (visitor, alert_id);

-- What senders wrote on their payments. IBM's data has none: only the attack demo adds some.
CREATE TABLE IF NOT EXISTS payment_notes (
    payment_id bigint PRIMARY KEY,
    note       text NOT NULL
);
