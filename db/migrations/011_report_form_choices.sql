-- 011: the final choices on the report form, before launch.
--
-- * Every choice table gets one `active` flag: "offered on the form". Old choices are switched off, never
--   deleted, so a report that used one keeps its meaning.
-- * Names are stored the way people read them ("Steam Deck", "UI & Menus"), not in lowercase.
-- * "What went wrong" and "Where in the game" are two clean questions (they used to overlap).
-- * Locations have a group, and the full list of places from the game.
-- * 0.8.0c is the current version.

-- ---------------------------------------------------------------------------
-- One flag on all five choice tables
-- ---------------------------------------------------------------------------
ALTER TABLE bug_types ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE systems   ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE locations ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE platforms ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE versions  ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE systems   SET active = (retired_in IS NULL);
UPDATE locations SET active = (retired_in IS NULL);
UPDATE versions  SET active = supported;

-- ---------------------------------------------------------------------------
-- What went wrong (the column is still bug_type_id)
-- ---------------------------------------------------------------------------
UPDATE bug_types SET name = 'Crash or freeze'        WHERE name = 'crash';
UPDATE bug_types SET name = 'Lag or low FPS'         WHERE name = 'performance';
UPDATE bug_types SET name = 'Audio problem'          WHERE name = 'audio';
UPDATE bug_types SET name = 'Exploit or cheat'       WHERE name = 'exploit';
UPDATE bug_types SET name = 'Progress or save lost'  WHERE name = 'progression';
UPDATE bug_types SET name = 'Other'                  WHERE name = 'other';
UPDATE bug_types SET name = 'UI', active = FALSE     WHERE name = 'ui';  -- "where", so it moved to Where
INSERT INTO bug_types (name) VALUES ('Visual glitch'), ('Doesn''t work as intended');

-- ---------------------------------------------------------------------------
-- Where in the game (the column is still system_id)
-- ---------------------------------------------------------------------------
UPDATE systems SET name = 'Base Building'        WHERE name = 'base building';
UPDATE systems SET name = 'Combat & Weapons'     WHERE name = 'weapons & combat';
UPDATE systems SET name = 'Crafting'             WHERE name = 'crafting';
UPDATE systems SET name = 'Enemies & AI'         WHERE name = 'enemies & ai';
UPDATE systems SET name = 'Inventory & Items'    WHERE name = 'inventory & containers';
UPDATE systems SET name = 'Menus & Settings'     WHERE name = 'settings & controls';
UPDATE systems SET name = 'Other'                WHERE name = 'other';
UPDATE systems SET name = 'Survival'             WHERE name = 'survival';
UPDATE systems SET name = 'Trading'              WHERE name = 'trading & vendors';
UPDATE systems SET name = 'Vehicles'             WHERE name = 'vehicles';
UPDATE systems SET name = 'World & Exploration'  WHERE name = 'world & exploration';
-- Folded into the choices above (or into "what went wrong"): kept for old reports, no longer offered.
UPDATE systems SET name = 'Clothing & Equipment', active = FALSE WHERE name = 'clothing & equipment';
UPDATE systems SET name = 'Saving & Loading',     active = FALSE WHERE name = 'saving & loading';
UPDATE systems SET name = 'UI & Menus',           active = FALSE WHERE name = 'ui & menus';

-- ---------------------------------------------------------------------------
-- Platforms and versions
-- ---------------------------------------------------------------------------
UPDATE platforms SET name = 'Windows'    WHERE name = 'windows';
UPDATE platforms SET name = 'Linux'      WHERE name = 'linux';
UPDATE platforms SET name = 'macOS'      WHERE name = 'macos';
UPDATE platforms SET name = 'Steam Deck' WHERE name = 'steamdeck';
UPDATE platforms SET name = 'Other'      WHERE name = 'other';

INSERT INTO versions (label, channel, released_on, supported) VALUES ('0.8.0c', 'stable', '2026-12-23', TRUE);

-- ---------------------------------------------------------------------------
-- Locations: three groups, all the places in the game
-- ---------------------------------------------------------------------------
ALTER TABLE locations ADD COLUMN category TEXT CHECK (category IN ('civilian', 'military', 'survivor'));

-- Places we already had, under their in-game names.
UPDATE locations SET name = 'Longdown Valley Resort' WHERE name = 'Longdown Valley';
UPDATE locations SET name = 'Gladewater Military'    WHERE name = 'Gladewater Military Camp';
UPDATE locations SET name = 'Astral Observatory'     WHERE name = 'The Aurora Astrophysical Observatory';
UPDATE locations SET name = 'Classified Area'        WHERE name = 'Redacted Area';
UPDATE locations SET name = 'Airfield'               WHERE name = 'Valley Airfield';
UPDATE locations SET name = 'Scavenger Safe Zones'   WHERE name = 'Scavenger Safe Zone';
UPDATE locations SET name = 'Valley Safe Zone'       WHERE name = 'The Valley Safe Zone';

UPDATE locations SET category = 'civilian' WHERE name IN (
    'Ellwood', 'Gladewater', 'Grain Valley', 'Lawrence Creek', 'Longdown Port', 'Longdown Valley Resort',
    'Lower Bottom', 'New Richland', 'Pacific Palm Mall', 'Private Bunker', 'Tropical Shell Hotel',
    'West Grove', 'Whitewood');
UPDATE locations SET category = 'military' WHERE name IN (
    'Airfield', 'Astral Observatory', 'Classified Area', 'Creek Prison', 'FOB Bravo',
    'Gladewater Military', 'Laboratory 1', 'Laboratory 2', 'Oil Rig');
UPDATE locations SET category = 'survivor' WHERE name IN (
    'Crashed Ship Safe Zone', 'Scavenger Safe Zones', 'Valley Safe Zone');

-- Places that were missing.
INSERT INTO locations (name, category) VALUES
    ('Offroad Raceway', 'civilian'), ('Sewer Entrance', 'civilian'), ('Subway Tunnels', 'civilian'),
    ('Sunken Ship', 'civilian'), ('SWAT Station', 'civilian'),
    ('Airfield Bunker', 'military'), ('Damaged Nuke', 'military'), ('FOB Alpha', 'military'),
    ('FOB Bravo Bunker', 'military'), ('FOB Bravo Checkpoint', 'military'), ('Infected Deadzone', 'military'),
    ('Patient Zero Decon Tent', 'military'),
    ('Military Trader', 'survivor'), ('Scoop''s Ice Cream Trader', 'survivor'), ('Trader Bob', 'survivor'),
    ('Trader Joe', 'survivor'), ('Walshie''s Vehicle Shop', 'survivor'), ('Wilson''s Shop', 'survivor');

ALTER TABLE locations ALTER COLUMN category SET NOT NULL;

-- ---------------------------------------------------------------------------
-- The dashboard view gains each place's group (new columns go at the end of a view)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW dashboard_reports WITH (security_barrier = true) AS
SELECT r.id,
       r.kind,
       r.status,
       r.title,
       r.description,
       r.steps_to_reproduce,
       r.expected_behavior,
       r.actual_behavior,
       bt.name  AS bug_type,
       s.name   AS system,
       l.name   AS location,
       p.name   AS platform,
       v.label  AS version,
       r.duplicate_of,
       r.created_at,
       r.updated_at,
       r.resolved_at,
       EXISTS (SELECT 1 FROM attachments a
                WHERE a.report_id = r.id AND a.deleted_at IS NULL) AS has_screenshot,
       l.category AS location_group
  FROM reports r
  LEFT JOIN bug_types bt ON bt.id = r.bug_type_id
  LEFT JOIN systems   s  ON s.id  = r.system_id
  LEFT JOIN locations l  ON l.id  = r.location_id
  LEFT JOIN platforms p  ON p.id  = r.platform_id
  LEFT JOIN versions  v  ON v.id  = r.version_id;
