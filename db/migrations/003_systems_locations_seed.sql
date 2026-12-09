-- 003: split "area" into game SYSTEM (what broke) and LOCATION (where), and seed
-- versions, systems and locations from the community wiki (Dec 2026).
--
-- A report can have both, either, or neither:
--   system = 'vehicles', location = 'Valley Airfield'
--   system = 'inventory & containers', location = NULL   (not tied to a place)

-- ---------------------------------------------------------------------------
-- areas -> systems
-- ---------------------------------------------------------------------------
ALTER TABLE areas   RENAME TO systems;
ALTER TABLE reports RENAME COLUMN area_id TO system_id;

-- ---------------------------------------------------------------------------
-- locations
-- ---------------------------------------------------------------------------
CREATE TABLE locations (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    introduced_in INTEGER REFERENCES versions(id),
    retired_in    INTEGER REFERENCES versions(id)
);

ALTER TABLE reports ADD COLUMN location_id INTEGER REFERENCES locations(id);
CREATE INDEX reports_system_idx   ON reports (system_id);
CREATE INDEX reports_location_idx ON reports (location_id);

-- ---------------------------------------------------------------------------
-- Seed: versions (wiki "Game Updates & Dev Notes")
-- `supported` = still accepting reports. Flip old ones to FALSE as patches ship.
-- ---------------------------------------------------------------------------
INSERT INTO versions (label, channel, released_on, supported) VALUES
    ('0.8',    'experimental', '2026-09-29', FALSE),  -- superseded by 0.8.0 stable
    ('0.8.0',  'stable',       '2026-11-05', TRUE),
    ('0.8.0b', 'stable',       '2026-11-17', TRUE);

-- ---------------------------------------------------------------------------
-- Seed: systems (what part of the game). Loosely follows the wiki's categories.
-- ---------------------------------------------------------------------------
INSERT INTO systems (name) VALUES
    ('weapons & combat'),          -- weapons, attachments, ammo
    ('enemies & ai'),              -- zombies, hostile survivors, animals
    ('vehicles'),
    ('crafting'),
    ('base building'),             -- base items, modular base items
    ('inventory & containers'),    -- backpacks, containers, item handling
    ('clothing & equipment'),
    ('survival'),                  -- food, drink, health, medical items
    ('trading & vendors'),
    ('world & exploration'),       -- map, loot, keycards, locked areas, events
    ('ui & menus'),
    ('saving & loading'),
    ('settings & controls'),
    ('other');

-- ---------------------------------------------------------------------------
-- Seed: locations (wiki Category:Locations)
-- ---------------------------------------------------------------------------
INSERT INTO locations (name) VALUES
    ('Crashed Ship Safe Zone'),
    ('Creek Prison'),
    ('Ellwood'),
    ('FOB Bravo'),
    ('Gladewater'),
    ('Gladewater Military Camp'),
    ('Grain Valley'),
    ('Laboratory 1'),
    ('Laboratory 2'),
    ('Lawrence Creek'),
    ('Longdown Port'),
    ('Longdown Valley'),
    ('Lower Bottom'),
    ('New Richland'),
    ('Oil Rig'),
    ('Pacific Palm Mall'),
    ('Private Bunker'),
    ('Redacted Area'),
    ('Scavenger Safe Zone'),
    ('The Aurora Astrophysical Observatory'),
    ('The Valley Safe Zone'),
    ('Tropical Shell Hotel'),
    ('Valley Airfield'),
    ('West Grove'),
    ('Whitewood');
