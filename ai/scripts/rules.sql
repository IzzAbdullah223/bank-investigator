CREATE EXTENSION IF NOT EXISTS vector;
DROP TABLE IF EXISTS rules;

CREATE TABLE rules (
    id        text PRIMARY KEY,
    source    text NOT NULL,
    url       text NOT NULL,
    place     text NOT NULL,  -- "Article (18)" or "Section 4.2"
    title     text NOT NULL,
    page      integer NOT NULL,
    body      text NOT NULL,
    embedding vector(384) NOT NULL,
    words     tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || body)) STORED
);
-- About 200 rows: Postgres compares with all of them in a moment, so no vector index is needed.
CREATE INDEX rules_words ON rules USING gin (words);
