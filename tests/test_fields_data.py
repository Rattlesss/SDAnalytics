"""The choices on the report form as they ship: names, groups, and what happens to old rows."""

from __future__ import annotations

import shutil

import psycopg
import pytest

from feedback_pipeline.migrate import MIGRATIONS_DIR, migrate

BUG_TYPES = {
    "Audio problem",
    "Crash or freeze",
    "Doesn't work as intended",
    "Exploit or cheat",
    "Lag or low FPS",
    "Other",
    "Progress or save lost",
    "Visual glitch",
}
SYSTEMS = {
    "Base Building",
    "Combat & Weapons",
    "Crafting",
    "Enemies & AI",
    "Inventory & Items",
    "Menus & Settings",
    "Other",
    "Survival",
    "Trading",
    "Vehicles",
    "World & Exploration",
}
PLATFORMS = {"Linux", "macOS", "Other", "Steam Deck", "Windows"}
VERSIONS = {"0.8.0", "0.8.0b", "0.8.0c"}

CIVILIAN = {
    "Ellwood",
    "Gladewater",
    "Grain Valley",
    "Lawrence Creek",
    "Longdown Port",
    "Longdown Valley Resort",
    "Lower Bottom",
    "New Richland",
    "Offroad Raceway",
    "Pacific Palm Mall",
    "Private Bunker",
    "Sewer Entrance",
    "Subway Tunnels",
    "Sunken Ship",
    "SWAT Station",
    "Tropical Shell Hotel",
    "West Grove",
    "Whitewood",
}
MILITARY = {
    "Airfield",
    "Airfield Bunker",
    "Astral Observatory",
    "Classified Area",
    "Creek Prison",
    "Damaged Nuke",
    "FOB Alpha",
    "FOB Bravo",
    "FOB Bravo Bunker",
    "FOB Bravo Checkpoint",
    "Gladewater Military",
    "Infected Deadzone",
    "Laboratory 1",
    "Laboratory 2",
    "Oil Rig",
    "Patient Zero Decon Tent",
}
SURVIVOR = {
    "Crashed Ship Safe Zone",
    "Military Trader",
    "Scavenger Safe Zones",
    "Scoop's Ice Cream Trader",
    "Trader Bob",
    "Trader Joe",
    "Valley Safe Zone",
    "Walshie's Vehicle Shop",
    "Wilson's Shop",
}


def _active(db, table, column="name"):
    return {r[0] for r in db.execute(f"SELECT {column} FROM {table} WHERE active")}


def test_the_dropdown_choices_are_exactly_these(db):
    assert _active(db, "bug_types") == BUG_TYPES
    assert _active(db, "systems") == SYSTEMS
    assert _active(db, "platforms") == PLATFORMS
    assert _active(db, "versions", "label") == VERSIONS


def test_every_place_is_in_one_of_three_groups(db):
    groups = {"civilian": CIVILIAN, "military": MILITARY, "survivor": SURVIVOR}
    for category, names in groups.items():
        rows = db.execute("SELECT name FROM locations WHERE active AND category = %s", (category,)).fetchall()
        assert {r[0] for r in rows} == names
    assert (len(CIVILIAN), len(MILITARY), len(SURVIVOR)) == (18, 16, 9)
    assert db.execute("SELECT count(*) FROM locations WHERE active").fetchone()[0] == 43
    assert not CIVILIAN & MILITARY and not CIVILIAN & SURVIVOR and not MILITARY & SURVIVOR


def test_a_place_must_have_a_known_group(db):
    for bad in (None, "other"):
        with pytest.raises(psycopg.errors.DatabaseError), db.transaction():
            db.execute("INSERT INTO locations (name, category) VALUES ('Nowhere', %s)", (bad,))


def test_every_name_is_written_properly_not_in_lowercase(db):
    for table, column in (
        ("bug_types", "name"),
        ("systems", "name"),
        ("locations", "name"),
        ("platforms", "name"),
        ("versions", "label"),
    ):
        for (name,) in db.execute(f"SELECT {column} FROM {table}"):
            assert name[0].isupper() or name[0].isdigit() or name == "macOS", (
                table,
                name,
            )  # retired rows too


def test_no_dropdown_is_longer_than_discord_allows(db):
    for table in ("bug_types", "systems", "platforms", "versions"):
        assert db.execute(f"SELECT count(*) FROM {table} WHERE active").fetchone()[0] <= 24  # room for Other
    for category in ("civilian", "military", "survivor"):
        count = db.execute("SELECT count(*) FROM locations WHERE active AND category = %s", (category,))
        assert count.fetchone()[0] <= 25


def test_the_dashboard_view_knows_each_places_group_and_still_hides_the_reporter(db):
    cursor = db.execute("SELECT * FROM dashboard_reports LIMIT 0")
    columns = [c.name for c in cursor.description]
    assert "location_group" in columns
    assert not [c for c in columns if "reporter" in c or "discord" in c or "uid" in c]


# --- upgrading a database that already holds reports -----------------------------------------


def test_reports_saved_under_the_old_options_keep_their_meaning(make_database, tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if not path.name.startswith(("011", "012", "013")):
            shutil.copy(path, before / path.name)
    url = make_database()
    migrate(url, before)  # the database as production has it today
    with psycopg.connect(url, autocommit=True) as conn:
        ids = {
            table: conn.execute(f"SELECT id FROM {table} WHERE {col} = %s", (name,)).fetchone()[0]
            for table, col, name in (
                ("bug_types", "name", "ui"),
                ("systems", "name", "saving & loading"),
                ("locations", "name", "Redacted Area"),
                ("platforms", "name", "steamdeck"),
                ("versions", "label", "0.8"),
            )
        }
        conn.execute(
            """INSERT INTO reports (kind, title, description, bug_type_id, system_id, location_id,
                                    platform_id, version_id)
               VALUES ('bug', 'old', 'old report', %s, %s, %s, %s, %s)""",
            (ids["bug_types"], ids["systems"], ids["locations"], ids["platforms"], ids["versions"]),
        )
    assert migrate(url) == [
        "011_report_form_choices.sql",
        "012_platform_order_and_mods.sql",
        "013_triage.sql",
    ]
    with psycopg.connect(url) as conn:
        conn.execute(
            "UPDATE reports SET status = 'triaged' WHERE title = 'old'"
        )  # approved, so the dashboard shows it
        row = conn.execute(
            "SELECT bug_type, system, location, platform, version FROM dashboard_reports WHERE title = 'old'"
        ).fetchone()
        assert row == ("UI", "Saving & Loading", "Classified Area", "Steam Deck", "0.8")
        retired = conn.execute(
            "SELECT (SELECT active FROM bug_types WHERE id = %s), (SELECT active FROM systems WHERE id = %s),"
            " (SELECT active FROM versions WHERE id = %s)",
            (ids["bug_types"], ids["systems"], ids["versions"]),
        ).fetchone()
        assert retired == (False, False, False)  # still there for history, no longer offered
