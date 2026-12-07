CREATE TYPE version_channel AS ENUM ('stable', 'experimental');

CREATE TABLE versions (
    id          SERIAL PRIMARY KEY,
    label       TEXT NOT NULL UNIQUE,        -- '0.7', '0.8'
    channel     version_channel NOT NULL,
    released_on DATE,
    supported   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE areas (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    introduced_in INTEGER REFERENCES versions(id),
    retired_in    INTEGER REFERENCES versions(id)
);

CREATE TABLE bug_types (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE platforms (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

INSERT INTO bug_types (name) VALUES
    ('crash'), ('exploit'), ('ui'), ('performance'), ('audio'), ('progression'), ('other');
INSERT INTO platforms (name) VALUES ('windows'), ('linux [unspported]'), ('MacOS [unspported]'), ('Steamdeck'), ('Other');
