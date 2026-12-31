CREATE TABLE IF NOT EXISTS listed_people (
    id            text PRIMARY KEY,  -- the reference number on the official list
    list          text NOT NULL,
    names         text[] NOT NULL,
    birth_years   integer[] NOT NULL,
    nationalities text[] NOT NULL
);

-- Made-up people. Which alert they belong to is random, and the AI agents never see them.
CREATE TABLE IF NOT EXISTS customers (
    account_id  text PRIMARY KEY,
    name_en     text NOT NULL,
    name_ar     text NOT NULL,
    birth_year  integer NOT NULL,
    nationality text NOT NULL,
    business    text NOT NULL,
    since       integer NOT NULL
);
TRUNCATE listed_people, customers;
